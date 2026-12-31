//! Character tagger ("HCTG"): a small bidirectional LSTM that reads the
//! letters together with dictionary matches and says, for every gap, whether
//! a space belongs there and what kind of gap it is.
//!
//! File layout (little endian):
//! ```text
//! "HCTG" u32:version
//! u32: vocab, emb, lex, classes, max_word, d, layers, tags
//! matrix embedding[vocab], lexicon_projection, start_length, end_length, user_space
//! matrix conv[d x 3w] + bias, then per layer and direction: input, recurrent, bias
//! matrix output + bias
//! lexicon: u32 count, count * 5-byte hash (sorted), count * u16 class mask
//! matrix = u32 rows, u32 cols, f32 scale[rows], i8 data[rows * cols]
//! vector = u32 len, f32 data[len]
//! ```

use super::mapped::Bytes;
use std::collections::HashMap;
use std::fmt;

#[derive(Debug)]
pub struct ModelError(pub String);

impl fmt::Display for ModelError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "spacing model: {}", self.0)
    }
}

impl std::error::Error for ModelError {}

/// Word classes of the lexicon, one bit each (tools/spacing/common.py).
pub mod class {
    pub const NOUN: u16 = 1;
    pub const PROPER: u16 = 1 << 1;
    pub const NEW: u16 = 1 << 2;
    pub const ADVERB: u16 = 1 << 3;
    pub const DETERMINER: u16 = 1 << 4;
    pub const DEPENDENT: u16 = 1 << 5;
    pub const VERB: u16 = 1 << 6;
    pub const COMPOUND: u16 = 1 << 7;
    pub const JOSA: u16 = 1 << 8;
    pub const EOMI: u16 = 1 << 9;
    pub const COUNT: usize = 12;
    /// Compound and derived verbs of three syllables or more, which 제47항
    /// keeps apart from an auxiliary. Read by the rules, not by the network.
    pub const LONG_VERB: u16 = 1 << 12;
    /// New words listed by hand that are never split inside (답정너). Together
    /// with VERB, whatever follows the word (킹받네). Read by the rules only.
    pub const FIXED: u16 = 1 << 13;
    /// Verbs that look like a verb and an auxiliary but are one dictionary
    /// word (물어보다, 도와주다, 살아가다). Read by the rules only.
    pub const WHOLE_VERB: u16 = 1 << 14;
    /// Classes whose longest match is given to the model as a length.
    pub const NOUNISH: u16 = NOUN | PROPER | NEW | ADVERB | DETERMINER | COMPOUND;
}

const MAGIC: &[u8; 4] = b"HCTG";
const VERSION: u32 = 1;
const LENGTH_DIM: usize = 8;

const JAMO0: u16 = 11173;
const LATIN0: u16 = JAMO0 + 51;
const DIGIT: u16 = LATIN0 + 26;
const END: u16 = DIGIT + 1;
const SYMBOL: u16 = END + 1;
const OTHER: u16 = SYMBOL + 1;

/// Letter number shared with training. 0 is reserved for "nothing here".
pub fn letter_id(c: char) -> u16 {
    match c {
        '가'..='힣' => (c as u32 - 0xAC00 + 1) as u16,
        '\u{3131}'..='\u{3163}' => JAMO0 + (c as u32 - 0x3131) as u16,
        'a'..='z' => LATIN0 + (c as u8 - b'a') as u16,
        'A'..='Z' => LATIN0 + (c as u8 - b'A') as u16,
        '.' | ',' | '?' | '!' | '…' | '。' | '、' | '？' | '！' | '，' | '~' => END,
        _ if c.is_numeric() => DIGIT,
        _ if c.is_alphabetic() => OTHER,
        _ => SYMBOL,
    }
}

const MUL: u64 = 0x9E37_79B9_7F4A_7C15;

fn mix(mut h: u64) -> u64 {
    h ^= h >> 29;
    h = h.wrapping_mul(0xBF58_476D_1CE4_E5B9);
    h ^ (h >> 32)
}

/// 40-bit key of a word given as letter numbers.
fn word_key(ids: &[u16]) -> u64 {
    let h = ids.iter().fold(ids.len() as u64, |h, &i| h.wrapping_mul(MUL).wrapping_add(i as u64 + 1));
    mix(h) >> 24
}

pub fn key_of(word: &str) -> u64 {
    word_key(&word.chars().map(letter_id).collect::<Vec<_>>())
}

/// 8-bit weights left in the model file; each row has its own scale.
struct Matrix {
    cols: usize,
    scale: Vec<f32>,
    at: usize,
}

impl Matrix {
    fn row<'a>(&self, file: &'a [u8], i: usize) -> &'a [u8] {
        &file[self.at + i * self.cols..][..self.cols]
    }
    fn copy_row(&self, file: &[u8], i: usize, out: &mut [f32]) {
        for (o, &w) in out.iter_mut().zip(self.row(file, i)) {
            *o = w as i8 as f32 * self.scale[i];
        }
    }
    /// out[i] += row(i) · x
    #[inline(always)]
    fn add_product(&self, file: &[u8], x: &[f32], short: &mut Vec<i16>, out: &mut [f32]) {
        // `x` in 13 bits. Whole numbers multiply several times faster than
        // floats, and a sum of 127 * 4095 over 4000 columns still fits 32 bits.
        const STEPS: f32 = 4095.0;
        let top = x.iter().fold(0f32, |m, v| m.max(v.abs()));
        if top == 0.0 {
            return;
        }
        short.clear();
        short.extend(x.iter().map(|v| (v * (STEPS / top)).round_ties_even() as i16));
        let rows = &file[self.at..self.at + self.scale.len() * self.cols];
        for ((o, row), scale) in out.iter_mut().zip(rows.chunks_exact(self.cols)).zip(&self.scale) {
            let sum: i32 = row.iter().zip(short.iter()).map(|(&w, &x)| w as i8 as i32 * x as i32).sum();
            *o += sum as f32 * (scale * (top / STEPS));
        }
    }
}

struct Reader<'a> {
    file: &'a [u8],
    at: usize,
}

impl<'a> Reader<'a> {
    fn take(&mut self, n: usize) -> Result<&'a [u8], ModelError> {
        let end = self.at.checked_add(n).filter(|&e| e <= self.file.len());
        let end = end.ok_or_else(|| ModelError("truncated file".into()))?;
        let bytes = &self.file[self.at..end];
        self.at = end;
        Ok(bytes)
    }
    fn u32(&mut self) -> Result<usize, ModelError> {
        Ok(u32::from_le_bytes(self.take(4)?.try_into().unwrap()) as usize)
    }
    fn floats(&mut self, n: usize) -> Result<Vec<f32>, ModelError> {
        let bytes = self.take(n.checked_mul(4).ok_or_else(|| ModelError("bad size".into()))?)?;
        let v: Vec<f32> = bytes.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
        if v.iter().any(|x| !x.is_finite()) {
            return Err(ModelError("non-finite weight".into()));
        }
        Ok(v)
    }
    fn matrix(&mut self, rows: usize, cols: usize) -> Result<Matrix, ModelError> {
        if (self.u32()?, self.u32()?) != (rows, cols) || cols == 0 {
            return Err(ModelError("unexpected matrix shape".into()));
        }
        let scale = self.floats(rows)?;
        let at = self.at;
        self.take(rows.checked_mul(cols).ok_or_else(|| ModelError("bad size".into()))?)?;
        Ok(Matrix { cols, scale, at })
    }
    fn vector(&mut self, len: usize) -> Result<Vec<f32>, ModelError> {
        if self.u32()? != len {
            return Err(ModelError("unexpected vector length".into()));
        }
        self.floats(len)
    }
}

struct Lstm {
    d: usize,
    input: Matrix,
    recurrent: Matrix,
    bias: Vec<f32>,
}

impl Lstm {
    /// Write this direction's outputs into `out` (stride 2d, at `offset`).
    #[inline(always)]
    fn run(&self, file: &[u8], xs: &[f32], reverse: bool, out: &mut [f32], offset: usize) {
        let (d, width) = (self.d, self.input.cols);
        let n = xs.len() / width;
        let (mut h, mut c, mut g, mut short) = (vec![0f32; d], vec![0f32; d], vec![0f32; 4 * d], Vec::new());
        for step in 0..n {
            let t = if reverse { n - 1 - step } else { step };
            g.copy_from_slice(&self.bias);
            self.input.add_product(file, &xs[t * width..(t + 1) * width], &mut short, &mut g);
            self.recurrent.add_product(file, &h, &mut short, &mut g);
            let (gates, rest) = g.split_at(2 * d);
            let ((input, forget), (new, output)) = (gates.split_at(d), rest.split_at(d));
            for ((((c, h), (i, f)), n), o) in c.iter_mut().zip(&mut h).zip(input.iter().zip(forget)).zip(new).zip(output) {
                *c = sigmoid(*f) * *c + sigmoid(*i) * tanh(*n);
                *h = sigmoid(*o) * tanh(*c);
            }
            out[t * 2 * d + offset..][..d].copy_from_slice(&h);
        }
    }
}

/// e^x within 2e-7 of its value, written so that it runs on several numbers
/// at once.
#[inline(always)]
fn exp(x: f32) -> f32 {
    // Adding this leaves the nearest whole number in the lowest bits.
    const ROUND: f32 = 12_582_912.0;
    let x = x.clamp(-87.0, 88.0);
    let shifted = x * std::f32::consts::LOG2_E + ROUND;
    let whole = shifted - ROUND;
    let r = (x - whole * 0.693_359_4) + whole * 2.121_944_4e-4;
    let p = 1.0 + r * (1.0 + r * (0.5 + r * (0.166_666_6 + r * (0.041_666_46 + r * (0.008_333_4 + r * 0.001_39)))));
    p * f32::from_bits((shifted.to_bits() << 23).wrapping_add(1.0f32.to_bits()))
}

#[inline(always)]
fn sigmoid(x: f32) -> f32 {
    1.0 / (1.0 + exp(-x))
}

#[inline(always)]
fn tanh(x: f32) -> f32 {
    1.0 - 2.0 / (1.0 + exp(2.0 * x))
}

#[inline(always)]
fn gelu(x: f32) -> f32 {
    0.5 * x * (1.0 + tanh(0.797_884_6 * (x + 0.044_715 * x * x * x)))
}

/// What the model says about the gap in front of one letter.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Gap {
    /// Probability of a space.
    pub space: f32,
    /// Auxiliary verb that may be joined (제47항), and one that may not.
    pub auxiliary: f32,
    pub strict_auxiliary: f32,
    /// Between two nouns of a noun run.
    pub compound: f32,
    /// Between a number and its unit.
    pub unit: f32,
    /// Coarse part of speech of the letter after the gap.
    pub tag: u8,
}

pub struct Tagger {
    classes: usize,
    max_word: usize,
    d: usize,
    tags: usize,
    embedding: Matrix,
    lexicon_projection: Matrix,
    lexicon_bias: Vec<f32>,
    start_length: Matrix,
    end_length: Matrix,
    user_space: Matrix,
    conv: Matrix,
    conv_bias: Vec<f32>,
    layers: Vec<[Lstm; 2]>,
    output: Matrix,
    output_bias: Vec<f32>,
    words: usize,
    keys: usize,
    masks: usize,
    file: Bytes,
}

impl Tagger {
    pub fn load(path: &std::path::Path) -> Result<Tagger, ModelError> {
        Tagger::parse(Bytes::open(path).map_err(|e| ModelError(e.to_string()))?)
    }

    pub fn parse(file: Bytes) -> Result<Tagger, ModelError> {
        let mut r = Reader { file: &file, at: 0 };
        if r.take(4)? != MAGIC || r.u32()? != VERSION as usize {
            return Err(ModelError("not a tagger file".into()));
        }
        let mut dims = [0usize; 8];
        for x in &mut dims {
            *x = r.u32()?;
        }
        let [vocab, emb, lex, classes, max_word, d, layer_count, tags] = dims;
        if vocab != OTHER as usize + 1 || classes != class::COUNT || max_word == 0 || max_word > 32
            || d == 0 || dims.iter().any(|&x| x > 1 << 16) || layer_count == 0 || layer_count > 8 {
            return Err(ModelError("unsupported shape".into()));
        }
        let width = emb + lex + 3 * LENGTH_DIM;
        let embedding = r.matrix(vocab, emb)?;
        let lexicon_projection = r.matrix(lex, 4 * classes)?;
        let lexicon_bias = r.vector(lex)?;
        let start_length = r.matrix(max_word + 1, LENGTH_DIM)?;
        let end_length = r.matrix(max_word + 1, LENGTH_DIM)?;
        let user_space = r.matrix(2, LENGTH_DIM)?;
        let conv = r.matrix(d, 3 * width)?;
        let conv_bias = r.vector(d)?;
        let mut layers = Vec::new();
        for i in 0..layer_count {
            let mut direction = || -> Result<Lstm, ModelError> {
                Ok(Lstm {
                    d,
                    input: r.matrix(4 * d, if i == 0 { d } else { 2 * d })?,
                    recurrent: r.matrix(4 * d, d)?,
                    bias: r.vector(4 * d)?,
                })
            };
            layers.push([direction()?, direction()?]);
        }
        let output = r.matrix(7 + tags, 2 * d)?;
        let output_bias = r.vector(7 + tags)?;
        let words = r.u32()?;
        let keys = r.at;
        r.take(words.checked_mul(5).ok_or_else(|| ModelError("bad size".into()))?)?;
        let masks = r.at;
        r.take(words * 2)?;
        Ok(Tagger {
            classes, max_word, d, tags, embedding, lexicon_projection, lexicon_bias, start_length, end_length,
            user_space, conv, conv_bias, layers, output, output_bias, words, keys, masks, file,
        })
    }

    pub fn max_word(&self) -> usize {
        self.max_word
    }

    fn lookup(&self, key: u64) -> u16 {
        let at = |i: usize| self.file[self.keys + i * 5..][..5].iter().rev().fold(0u64, |v, &b| v << 8 | b as u64);
        let (mut lo, mut hi) = (0, self.words);
        while lo < hi {
            let mid = (lo + hi) / 2;
            match at(mid).cmp(&key) {
                std::cmp::Ordering::Less => lo = mid + 1,
                std::cmp::Ordering::Greater => hi = mid,
                std::cmp::Ordering::Equal => {
                    let mask = &self.file[self.masks + mid * 2..][..2];
                    return u16::from_le_bytes([mask[0], mask[1]]);
                }
            }
        }
        0
    }

    /// Classes of a word, 0 when it is in neither the lexicon nor `extra`.
    pub fn classes_of(&self, word: &str) -> u16 {
        self.lookup(key_of(word))
    }

    /// Read `letters` (no spaces). `given[i]` marks a space the user typed
    /// before letter i; `extra` holds the user's own words by `key_of`.
    pub fn read(&self, letters: &[char], given: &[bool], extra: &HashMap<u64, u16>) -> Vec<Gap> {
        #[cfg(target_arch = "x86_64")]
        if std::arch::is_x86_feature_detected!("avx2") {
            // Safe: the processor has just been checked for AVX2.
            return unsafe { self.read_avx2(letters, given, extra) };
        }
        self.compute(letters, given, extra)
    }

    #[cfg(target_arch = "x86_64")]
    #[target_feature(enable = "avx2")]
    unsafe fn read_avx2(&self, letters: &[char], given: &[bool], extra: &HashMap<u64, u16>) -> Vec<Gap> {
        self.compute(letters, given, extra)
    }

    #[inline(always)]
    fn compute(&self, letters: &[char], given: &[bool], extra: &HashMap<u64, u16>) -> Vec<Gap> {
        let n = letters.len();
        if n == 0 {
            return Vec::new();
        }
        let file: &[u8] = &self.file;
        let ids: Vec<u16> = letters.iter().map(|&c| letter_id(c)).collect();
        // Dictionary matches: classes that begin, continue and end at a letter.
        let mut marks = vec![[0u16; 4]; n];
        let (mut starts, mut ends) = (vec![0usize; n], vec![0usize; n]);
        for a in 0..n {
            for len in 1..=self.max_word.min(n - a) {
                let key = word_key(&ids[a..a + len]);
                let mask = self.lookup(key) | extra.get(&key).copied().unwrap_or(0);
                if mask == 0 {
                    continue;
                }
                if len == 1 {
                    marks[a][3] |= mask;
                    continue;
                }
                let b = a + len - 1;
                marks[a][0] |= mask;
                marks[b][2] |= mask;
                marks[a + 1..b].iter_mut().for_each(|m| m[1] |= mask);
                if mask & class::NOUNISH != 0 {
                    starts[a] = starts[a].max(len);
                    ends[b] = ends[b].max(len);
                }
            }
        }
        let (emb, lex) = (self.embedding.cols, self.lexicon_bias.len());
        let width = emb + lex + 3 * LENGTH_DIM;
        // One empty position on each side stands for the edge of the text.
        let mut input = vec![0f32; (n + 2) * width];
        let mut bits = vec![0f32; 4 * self.classes];
        let mut short = Vec::new();
        for t in 0..n {
            let x = &mut input[(t + 1) * width..(t + 2) * width];
            self.embedding.copy_row(file, ids[t] as usize, &mut x[..emb]);
            for (kind, &mask) in marks[t].iter().enumerate() {
                for c in 0..self.classes {
                    bits[kind * self.classes + c] = (mask >> c & 1) as f32;
                }
            }
            x[emb..emb + lex].copy_from_slice(&self.lexicon_bias);
            self.lexicon_projection.add_product(file, &bits, &mut short, &mut x[emb..emb + lex]);
            let tail = &mut x[emb + lex..];
            self.start_length.copy_row(file, starts[t], &mut tail[..LENGTH_DIM]);
            self.end_length.copy_row(file, ends[t], &mut tail[LENGTH_DIM..2 * LENGTH_DIM]);
            self.user_space.copy_row(file, given.get(t).copied().unwrap_or(false) as usize, &mut tail[2 * LENGTH_DIM..]);
        }
        let mut xs = vec![0f32; n * self.d];
        for (t, out) in xs.chunks_exact_mut(self.d).enumerate() {
            out.copy_from_slice(&self.conv_bias);
            self.conv.add_product(file, &input[t * width..(t + 3) * width], &mut short, out);
            out.iter_mut().for_each(|v| *v = gelu(*v));
        }
        for [forward, backward] in &self.layers {
            let mut out = vec![0f32; n * 2 * self.d];
            forward.run(file, &xs, false, &mut out, 0);
            backward.run(file, &xs, true, &mut out, self.d);
            xs = out;
        }
        xs.chunks_exact(2 * self.d)
            .map(|x| {
                let mut o = self.output_bias.clone();
                self.output.add_product(file, x, &mut short, &mut o);
                let kinds = [exp(o[1]), exp(o[2]), exp(o[3])];
                let total: f32 = kinds.iter().sum();
                let tags = &o[6..6 + self.tags];
                let best = (0..tags.len()).fold(0, |b, i| if tags[i] > tags[b] { i } else { b });
                Gap {
                    space: sigmoid(o[0]),
                    auxiliary: kinds[1] / total,
                    strict_auxiliary: kinds[2] / total,
                    compound: sigmoid(o[4]),
                    unit: sigmoid(o[5]),
                    tag: best as u8,
                }
            })
            .collect()
    }
}
