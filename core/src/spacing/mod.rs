//! Spacing: the character tagger (`tagger`) reads a line together with its
//! dictionary, the user's settings and words (`rules`) decide each gap, and
//! addresses, numbers and file names (`protected`) stay as typed.

pub mod mapped;
pub mod protected;
pub mod rules;
pub mod tagger;

use crate::jamo::is_hangul_letter;
pub use rules::Rules;
pub use tagger::Tagger;

/// Characters the model sees. Everything else is copied through verbatim.
fn is_prose(c: char) -> bool {
    is_hangul_letter(c) || c.is_ascii_digit()
}

/// Punctuation after which a following Korean word starts a new eojeol.
fn ends_clause(c: char) -> bool {
    matches!(c, '.' | ',' | '?' | '!' | '…' | '。' | '、' | '？' | '！' | '，')
}

/// Space `text` with `space_run` applied to each run of Korean letters and
/// digits. Existing spaces are kept, other characters are never altered and
/// a space is added after clause punctuation that is followed by Korean.
pub fn space_text(text: &str, mut space_run: impl FnMut(&str) -> String) -> String {
    let chars: Vec<char> = text.chars().collect();
    let mut out = String::with_capacity(text.len() + 16);
    let mut i = 0;
    while i < chars.len() {
        let c = chars[i];
        if is_prose(c) {
            let start = i;
            while i < chars.len() && is_prose(chars[i]) {
                i += 1;
            }
            let run: String = chars[start..i].iter().collect();
            let spaced = space_run(&run);
            out.push_str(if same_letters(&run, &spaced) { &spaced } else { &run });
            continue;
        }
        out.push(c);
        if ends_clause(c) {
            if let Some(&next) = chars.get(i + 1) {
                let prev_digit = i > 0 && chars[i - 1].is_ascii_digit();
                if is_hangul_letter(next) && !(prev_digit && c == ',') {
                    out.push(' ');
                }
            }
        }
        i += 1;
    }
    out
}

/// Insert the boundary after clause punctuation followed by Korean
/// (`간다.그리고` -> `간다. 그리고`) before a backend sees the text, so no
/// backend mistakes an unspaced sentence for a file name or identifier.
pub fn prepare(text: &str) -> String {
    let chars: Vec<char> = text.chars().collect();
    let mut out = String::with_capacity(text.len() + 8);
    for (i, &c) in chars.iter().enumerate() {
        out.push(c);
        if ends_clause(c) {
            if let Some(&next) = chars.get(i + 1) {
                let prev_digit = i > 0 && chars[i - 1].is_ascii_digit();
                if is_hangul_letter(next) && !(prev_digit && c == ',') {
                    out.push(' ');
                }
            }
        }
    }
    out
}

/// True when `b` differs from `a` only by ASCII spaces.
pub fn same_letters(a: &str, b: &str) -> bool {
    a.chars().filter(|&c| c != ' ').eq(b.chars().filter(|&c| c != ' '))
}

/// True when every space of `original` survives in `spaced`, so a backend
/// never removes a boundary the user typed on purpose.
pub fn keeps_spaces(original: &str, spaced: &str) -> bool {
    let cuts = |s: &str| {
        let mut pos = 0usize;
        let mut v = Vec::new();
        for c in s.chars() {
            if c == ' ' {
                v.push(pos);
            } else {
                pos += 1;
            }
        }
        v.dedup();
        v
    };
    let want = cuts(original);
    let got = cuts(spaced);
    want.iter().all(|p| got.binary_search(p).is_ok())
}

/// Accept a backend result only if it is a pure respacing of the input.
pub fn checked(original: &str, spaced: Option<String>) -> String {
    match spaced {
        Some(s) if same_letters(original, &s) && keeps_spaces(original, &s) => merge_spaces(original, &s),
        _ => original.to_string(),
    }
}

/// Spaces before each letter (and after the last): the user's own count, or
/// one space where only the backend put a boundary. Edges stay as typed.
fn merge_spaces(original: &str, spaced: &str) -> String {
    fn runs(s: &str) -> Vec<usize> {
        let mut v = vec![0usize];
        for c in s.chars() {
            if c == ' ' {
                *v.last_mut().unwrap() += 1;
            } else {
                v.push(0);
            }
        }
        v
    }
    let typed = runs(original);
    let got = runs(spaced);
    let letters: Vec<char> = original.chars().filter(|&c| c != ' ').collect();
    let mut out = String::with_capacity(spaced.len());
    for (i, c) in letters.iter().enumerate() {
        let n = if i == 0 { typed[0] } else { typed[i].max(got[i].min(1)) };
        out.extend(std::iter::repeat(' ').take(n));
        out.push(*c);
    }
    out.extend(std::iter::repeat(' ').take(*typed.last().unwrap()));
    out
}

/// Names of the conversion candidates (특수문자, 대문자알파 …; `ALIASES` and
/// `GROUPS` in engine/hangul_ime/symbols.py). Typed alone, one stays whole so
/// that its candidates can be found.
fn is_conversion_name(text: &str) -> bool {
    include_str!("names.txt").lines().any(|name| name == text)
}

/// The spacing engine: the tagger's reading of a line, then the user's rules.
pub struct Engine {
    tagger: Tagger,
    rules: Rules,
    /// The user's own words as extra dictionary entries.
    own: std::collections::HashMap<u64, u16>,
}

impl Engine {
    pub fn new(tagger: Tagger) -> Engine {
        Engine { tagger, rules: Rules::default(), own: Default::default() }
    }

    pub fn configure(&mut self, rules: Rules) {
        self.own = own_words(&rules);
        self.rules = rules;
    }

    pub fn space(&self, text: &str) -> String {
        self.space_with(text, &self.rules, &self.own)
    }

    /// Space with other settings, e.g. for the example in the settings window.
    pub fn preview(&self, text: &str, rules: &Rules) -> String {
        self.space_with(text, rules, &own_words(rules))
    }

    fn space_with(&self, text: &str, rules: &Rules, own: &std::collections::HashMap<u64, u16>) -> String {
        if !rules.enabled || is_conversion_name(text) {
            return text.to_string();
        }
        let chars: Vec<char> = text.chars().collect();
        let mut out = String::with_capacity(text.len() + text.len() / 4);
        let mut i = 0;
        while i < chars.len() {
            // Layout (line breaks, tabs, runs of spaces) separates lines of
            // prose and is copied as it is.
            let layout = |i: usize| {
                chars[i].is_whitespace()
                    && (chars[i] != ' ' || i == 0 || i + 1 == chars.len() || chars[i - 1].is_whitespace() || chars[i + 1].is_whitespace())
            };
            if layout(i) {
                out.push(chars[i]);
                i += 1;
                continue;
            }
            let end = (i..chars.len()).find(|&k| layout(k)).unwrap_or(chars.len());
            self.space_line(&chars[i..end], rules, own, &mut out);
            i = end;
        }
        out
    }

    /// The tagger's reading. It does not see letters typed twice: 국밥ㅂ, 야ㅏㅏ.
    fn read(&self, letters: &[char], typed: &[bool], own: &std::collections::HashMap<u64, u16>) -> Vec<tagger::Gap> {
        let mut last = ' ';
        let kept: Vec<usize> = (0..letters.len())
            .filter(|&i| {
                let again = !typed[i] && repeats(last, letters[i]);
                if !again {
                    last = letters[i];
                }
                !again
            })
            .collect();
        if kept.len() == letters.len() {
            return self.tagger.read(letters, typed, own);
        }
        let (l, t): (Vec<char>, Vec<bool>) = kept.iter().map(|&i| (letters[i], typed[i])).unzip();
        let mut gaps = vec![tagger::Gap::default(); letters.len()];
        for (i, gap) in kept.into_iter().zip(self.tagger.read(&l, &t, own)) {
            gaps[i] = gap;
        }
        gaps
    }

    fn space_line(&self, line: &[char], rules: &Rules, own: &std::collections::HashMap<u64, u16>, out: &mut String) {
        if !line.iter().any(|&c| is_hangul_letter(c)) {
            return out.extend(line);
        }
        let (mut letters, mut typed) = (Vec::new(), Vec::new());
        // Letters whose gap in front must stay as typed.
        let (mut fixed, ranges) = (Vec::new(), protected::protected_ranges(line));
        for (at, &c) in line.iter().enumerate() {
            if c != ' ' {
                fixed.push(ranges.iter().any(|&(a, b)| a < at && at <= b));
                typed.push(at > 0 && line[at - 1] == ' ' && (rules.keep_typed_spaces || *fixed.last().unwrap()));
                letters.push(c);
            }
        }
        let gaps = self.read(&letters, &typed, own);
        let cut = rules.decide(&letters, &typed, &gaps, |w| self.tagger.classes_of(w));
        for (i, &c) in letters.iter().enumerate() {
            if if fixed[i] { typed[i] } else { cut[i] } {
                out.push(' ');
            }
            out.push(c);
        }
    }
}

/// `letter` alone repeats the end of the syllable before it. ㅠㅠ, ㅋㅋ and ㅎㅎ
/// are words of their own.
fn repeats(syllable: char, letter: char) -> bool {
    if !('가'..='힣').contains(&syllable) || "ㅠㅜㅋㅎ".contains(letter) {
        return false;
    }
    const FINALS: &str = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ";
    let k = syllable as u32 - '가' as u32;
    let end = match k % 28 {
        0 => char::from_u32('ㅏ' as u32 + k / 28 % 21),
        f => FINALS.chars().nth(f as usize),
    };
    end == Some(letter)
}

fn own_words(rules: &Rules) -> std::collections::HashMap<u64, u16> {
    rules.words.iter().map(|w| (tagger::key_of(w), tagger::class::NEW)).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fake(run: &str) -> String {
        // Space after every 는 / 에 for predictable tests.
        let mut out = String::new();
        let chars: Vec<char> = run.chars().collect();
        for (i, c) in chars.iter().enumerate() {
            out.push(*c);
            if (*c == '는' || *c == '에') && i + 1 < chars.len() {
                out.push(' ');
            }
        }
        out
    }

    #[test]
    fn conversion_names_stay_whole() {
        assert!(is_conversion_name("특수문자") && is_conversion_name("히라가나"));
        assert!(!is_conversion_name("특수문자를") && !is_conversion_name(""));
    }

    #[test]
    fn letters_typed_twice() {
        assert!(repeats('밥', 'ㅂ') && repeats('야', 'ㅑ') && repeats('할', 'ㄹ') && repeats('와', 'ㅘ'));
        assert!(!repeats('유', 'ㅠ') && !repeats('밥', 'ㅏ') && !repeats('가', 'ㄱ') && !repeats('a', 'ㅏ'));
    }

    #[test]
    fn runs_and_punctuation() {
        assert_eq!(space_text("나는학교에간다", fake), "나는 학교에 간다");
        assert_eq!(space_text("나는학교에간다.그는집에", fake), "나는 학교에 간다. 그는 집에");
        assert_eq!(space_text("3.14는", fake), "3.14는");
        assert_eq!(space_text("1,000원에", fake), "1,000원에");
        assert_eq!(space_text("\"안녕\"이라고", fake), "\"안녕\"이라고");
        assert_eq!(space_text("나는 학교에", fake), "나는 학교에");
    }

    #[test]
    fn prepare_splits_clauses() {
        assert_eq!(prepare("간다.그리고3개"), "간다. 그리고3개");
        assert_eq!(prepare("3.14배, 1,000원"), "3.14배, 1,000원");
        assert_eq!(prepare("왜?정말"), "왜? 정말");
        assert_eq!(prepare("a.b"), "a.b");
    }

    #[test]
    fn checks() {
        assert!(same_letters("나는학교", "나는 학교"));
        assert!(!same_letters("나는학교", "나는 학 고"));
        assert!(keeps_spaces("하늘 공활한데", "하늘 공 활한데"));
        assert!(!keeps_spaces("하늘 공활한데", "하늘공활한데"));
        assert_eq!(checked("가나", Some("가 다".into())), "가나");
        assert_eq!(checked("가나", Some("가  나 ".into())), "가 나");
        assert_eq!(checked("가  나다", Some("가  나 다".into())), "가  나 다");
        assert_eq!(checked("가나", None), "가나");
    }
}
