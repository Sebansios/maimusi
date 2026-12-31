//! Romanization of Hangul in three systems, each with its published variants.
//!
//! - 국어의 로마자 표기법 (Revised Romanization, 문화관광부 고시 제2000-8호):
//!   by pronunciation; with the hyphen chapter 3 clause 2 allows; or by
//!   spelling, the reversible form for scholarship of chapter 3 clause 8.
//! - McCune–Reischauer: the 1939 original; the South Korean standard of
//!   1984–2000 (문교부 고시), with or without its breves and apostrophes; and
//!   the North Korean guideline of 1992 (UNGEGN working paper 46).
//! - Yale (Martin): ㅜ always wu, or u after labials.
//!
//! All but the spelling form and Yale transcribe pronunciation, so words first
//! go through a model of the standard pronunciation rules (표준 발음법):
//! liaison including clusters, ㅎ deletion and aspiration, palatalization,
//! coda neutralization and cluster simplification, nasalization, nasalization
//! of ㄹ and lateralization. Tensification is left out, as the standards ask.
//! Rules that depend on word structure (ㄴ insertion, 신문로 as 신문노, the
//! voiceless letters McCune–Reischauer uses for tensed stops) are not modelled.

use crate::jamo::{decompose, CHO, JONG, JUNG};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum System {
    /// 중앙로 jungangno.
    Revised,
    /// 중앙로 jung-angno: a hyphen where the letters could be regrouped.
    RevisedHyphen,
    /// 중앙로 jung-anglo: letter by letter, silent ㅇ as a hyphen.
    RevisedSpelling,
    /// 신촌 sinch'on, 연구 yŏn'gu.
    McCune1939,
    /// 신촌 shinch'on, 연구 yŏn-gu.
    McCune1984,
    /// 신촌 shinchon, 연구 yon-gu.
    McCune1984Plain,
    /// 신촌 sinchon, 연구 yŏn-gu, 독립 tongrip.
    McCuneNorth,
    /// ㅜ is always wu, so 부 pwu and 브 pu stay apart.
    Yale,
    /// Martin's shorthand: ㅜ is u after ㅁ ㅂ ㅃ ㅍ (무슨 musun). 부 and 브 are then both pu.
    YaleShort,
}

impl System {
    /// The three systems in the form used unless the user chose another.
    pub const DEFAULTS: [System; 3] = [System::Revised, System::McCune1939, System::Yale];

    /// The variant a setting names, with its place in `DEFAULTS`.
    pub fn from_option(key: &str, value: &str) -> Option<(usize, System)> {
        Some(match (key, value) {
            ("roman_revised", "pronunciation") => (0, System::Revised),
            ("roman_revised", "hyphen") => (0, System::RevisedHyphen),
            ("roman_revised", "spelling") => (0, System::RevisedSpelling),
            ("roman_mccune", "1939") => (1, System::McCune1939),
            ("roman_mccune", "1984") => (1, System::McCune1984),
            ("roman_mccune", "1984plain") => (1, System::McCune1984Plain),
            ("roman_mccune", "north") => (1, System::McCuneNorth),
            ("roman_yale", "wu") => (2, System::Yale),
            ("roman_yale", "u") => (2, System::YaleShort),
            _ => return None,
        })
    }

    pub fn label(self) -> &'static str {
        match self {
            System::Revised | System::RevisedHyphen | System::RevisedSpelling => "로마자 표기법",
            System::McCune1939 | System::McCune1984 | System::McCune1984Plain | System::McCuneNorth => "매큔–라이샤워",
            System::Yale | System::YaleShort => "예일",
        }
    }
}

/// A syllable as compatibility jamo; `ini == None` is the silent ㅇ.
#[derive(Clone, Debug, PartialEq, Eq)]
struct Syl {
    ini: Option<char>,
    vow: char,
    fin: Vec<char>,
}

fn split_final(t: char) -> Vec<char> {
    match t {
        'ㄳ' => vec!['ㄱ', 'ㅅ'],
        'ㄵ' => vec!['ㄴ', 'ㅈ'],
        'ㄶ' => vec!['ㄴ', 'ㅎ'],
        'ㄺ' => vec!['ㄹ', 'ㄱ'],
        'ㄻ' => vec!['ㄹ', 'ㅁ'],
        'ㄼ' => vec!['ㄹ', 'ㅂ'],
        'ㄽ' => vec!['ㄹ', 'ㅅ'],
        'ㄾ' => vec!['ㄹ', 'ㅌ'],
        'ㄿ' => vec!['ㄹ', 'ㅍ'],
        'ㅀ' => vec!['ㄹ', 'ㅎ'],
        'ㅄ' => vec!['ㅂ', 'ㅅ'],
        c => vec![c],
    }
}

fn to_syl(c: char) -> Option<Syl> {
    let (l, v, t) = decompose(c)?;
    let ini = CHO[l as usize];
    Some(Syl {
        ini: if ini == 'ㅇ' { None } else { Some(ini) },
        vow: JUNG[v as usize],
        fin: if t == 0 { Vec::new() } else { split_final(JONG[t as usize]) },
    })
}

fn aspirate(c: char) -> char {
    match c {
        'ㄱ' | 'ㄲ' | 'ㅋ' => 'ㅋ',
        'ㄷ' | 'ㅅ' | 'ㅆ' | 'ㅌ' => 'ㅌ',
        'ㅂ' | 'ㅍ' => 'ㅍ',
        'ㅈ' | 'ㅊ' => 'ㅊ',
        c => c,
    }
}

fn is_obstruent(c: char) -> bool {
    matches!(c, 'ㄱ' | 'ㄲ' | 'ㅋ' | 'ㄷ' | 'ㅅ' | 'ㅆ' | 'ㅈ' | 'ㅊ' | 'ㅌ' | 'ㅂ' | 'ㅍ')
}

/// Reduce a coda before a consonant or at the end of a word.
fn close_coda(fin: &mut Vec<char>, next: Option<char>) {
    if fin.len() == 2 {
        let keep = match (fin[0], fin[1]) {
            ('ㄹ', 'ㄱ') if next == Some('ㄱ') => 'ㄹ',
            ('ㄹ', 'ㄱ') => 'ㄱ',
            ('ㄹ', 'ㅁ') => 'ㅁ',
            ('ㄹ', 'ㅍ') => 'ㅂ',
            ('ㄹ', _) => 'ㄹ',
            (a, _) => a, // ㄳ ㄵ ㄶ ㅄ keep the first consonant
        };
        *fin = vec![keep];
    }
    if let Some(c) = fin.first_mut() {
        *c = match *c {
            'ㄲ' | 'ㅋ' => 'ㄱ',
            'ㅅ' | 'ㅆ' | 'ㅈ' | 'ㅊ' | 'ㅌ' | 'ㅎ' => 'ㄷ',
            'ㅍ' => 'ㅂ',
            c => c,
        };
    }
}

/// Revised Romanization fuses ㅎ with the stop before it in verbs, adjectives
/// and adverbs (잡혀 japyeo, 급히 geupi) but writes it out inside nouns (묵호
/// mukho, 북한 bukhan). Without a dictionary the syllable decides: 히·혀 are
/// suffixes, 하다 has few forms, and the nouns that look like them are listed.
fn fuses_h(word: &[char], i: usize) -> bool {
    const NOUNS: [&str; 24] = [
        "축하", "낙하", "박하", "각하", "입하", "직하", "목하", "북한", "극한", "국한", "북해", "흑해", "독해", "곡해",
        "박해", "육해", "백해", "역할", "직할", "직함", "목함", "적함", "집합", "복합",
    ];
    match word[i] {
        '히' | '힌' | '힐' | '힘' | '힙' | '혀' | '혔' => true,
        '합' => matches!(word.get(i + 1), Some('니' | '시' | '디')),
        '하' | '한' | '할' | '함' | '해' | '했' => {
            let pair: String = word[i - 1..=i].iter().collect();
            !NOUNS.contains(&pair.as_str())
        }
        _ => false,
    }
}

/// Pronunciation of one run of Hangul syllables, as `system` writes it down.
fn pronounce(word: &[char], system: System) -> Vec<Syl> {
    let mut s: Vec<Syl> = word.iter().copied().filter_map(to_syl).collect();
    let revised = matches!(system, System::Revised | System::RevisedHyphen);
    let north = system == System::McCuneNorth;
    for i in 0..s.len() {
        let last = i + 1 == s.len();
        if last {
            let mut fin = std::mem::take(&mut s[i].fin);
            close_coda(&mut fin, None);
            s[i].fin = fin;
            break;
        }
        let (left, right) = s.split_at_mut(i + 1);
        let a = &mut left[i].fin;
        let b = &mut right[0];

        // ㅎ in the coda.
        if a.last() == Some(&'ㅎ') {
            match b.ini {
                None => {
                    a.pop();
                }
                Some(c @ ('ㄱ' | 'ㄷ' | 'ㅈ')) => {
                    a.pop();
                    b.ini = Some(aspirate(c));
                }
                Some('ㅅ') => {
                    a.pop();
                }
                Some('ㄴ') => {
                    a.pop();
                    if a.is_empty() {
                        a.push('ㄴ');
                    }
                }
                _ => {
                    a.pop();
                    if a.is_empty() {
                        a.push('ㄷ');
                    }
                }
            }
        }
        // Obstruent + ㅎ -> aspirate (국화 구콰, 밝히다 발키다).
        let mut from_d = false;
        if b.ini == Some('ㅎ') {
            if let Some(&c) = a.last() {
                if is_obstruent(c) {
                    let asp = aspirate(match c {
                        'ㅅ' | 'ㅆ' | 'ㅈ' | 'ㅊ' | 'ㅌ' => 'ㄷ',
                        c => c,
                    });
                    from_d = asp == 'ㅌ' && matches!(word[i + 1], '히' | '힌' | '힐' | '힘' | '힙' | '혀' | '혔');
                    // McCune and Reischauer wrote the two sounds (못하다
                    // mothada, 국화 kukhwa) except where they give ㅊ.
                    let written_out = if revised { !fuses_h(word, i + 1) } else { system == System::McCune1939 };
                    if from_d || !written_out {
                        a.pop();
                        b.ini = Some(asp);
                    }
                }
            }
        }
        // Palatalization (굳이 구지, 같이 가치, 닫히다 다치다, 닫혀 다쳐).
        if from_d {
            b.ini = Some('ㅊ');
        } else if b.vow == 'ㅣ' && b.ini.is_none() {
            let to = match a.last() {
                Some('ㄷ') => Some('ㅈ'),
                Some('ㅌ') => Some('ㅊ'),
                _ => None,
            };
            if to.is_some() {
                a.pop();
                b.ini = to;
            }
        }
        // Liaison: the (last) coda consonant moves to an empty onset.
        if b.ini.is_none() && !a.is_empty() && a.last() != Some(&'ㅇ') {
            b.ini = a.pop();
        }
        let next = b.ini;
        close_coda(a, next);
        let Some(n) = b.ini else { continue };
        let Some(&f) = a.first() else { continue };
        let mut f = f;
        let mut n = n;
        // Nasalization of obstruent codas (국물 궁물, 밥만 밤만, 독립 동닙).
        if matches!(n, 'ㄴ' | 'ㅁ' | 'ㄹ') {
            f = match f {
                'ㄱ' => 'ㅇ',
                'ㄷ' => 'ㄴ',
                'ㅂ' => 'ㅁ',
                f => f,
            };
        }
        // ㄹ after ㅁ and ㅇ is ㄴ (종로 종노), and ㄴ next to ㄹ is ㄹ (신라 실라,
        // 설날 설랄). The North Korean guideline keeps both letters.
        if !north {
            match (f, n) {
                ('ㅁ' | 'ㅇ', 'ㄹ') => n = 'ㄴ',
                ('ㄴ', 'ㄹ') => f = 'ㄹ',
                ('ㄹ', 'ㄴ') => n = 'ㄹ',
                _ => {}
            }
        }
        a[0] = f;
        b.ini = Some(n);
    }
    s
}

fn vowel_rr(v: char) -> &'static str {
    match v {
        'ㅏ' => "a",
        'ㅐ' => "ae",
        'ㅑ' => "ya",
        'ㅒ' => "yae",
        'ㅓ' => "eo",
        'ㅔ' => "e",
        'ㅕ' => "yeo",
        'ㅖ' => "ye",
        'ㅗ' => "o",
        'ㅘ' => "wa",
        'ㅙ' => "wae",
        'ㅚ' => "oe",
        'ㅛ' => "yo",
        'ㅜ' => "u",
        'ㅝ' => "wo",
        'ㅞ' => "we",
        'ㅟ' => "wi",
        'ㅠ' => "yu",
        'ㅡ' => "eu",
        'ㅢ' => "ui",
        _ => "i",
    }
}

fn vowel_mr(v: char) -> &'static str {
    match v {
        'ㅓ' => "ŏ",
        'ㅕ' => "yŏ",
        'ㅝ' => "wŏ",
        'ㅡ' => "ŭ",
        'ㅢ' => "ŭi",
        v => vowel_rr(v),
    }
}

fn coda_roman(c: char) -> &'static str {
    match c {
        'ㄱ' => "k",
        'ㄴ' => "n",
        'ㄷ' => "t",
        'ㄹ' => "l",
        'ㅁ' => "m",
        'ㅂ' => "p",
        _ => "ng",
    }
}

/// Whether two vowels in a row could be read as another pair (해운 hae-un, not
/// ha-eun) or as one vowel (구이 gu-i, not ㄱㅢ).
fn vowels_run_together(a: char, b: char) -> bool {
    let is_vowel = |x: &str| JUNG.iter().any(|&v| vowel_rr(v) == x);
    let (a, b) = (vowel_rr(a), vowel_rr(b));
    let s = format!("{a}{b}");
    is_vowel(&s) || (1..s.len()).any(|k| k != a.len() && is_vowel(&s[..k]) && is_vowel(&s[k..]))
}

/// ㅇ + a vowel (중앙 jung-ang) reads like ㄴ + ㄱ (반구대 ban-gudae). Before y and
/// w the standards themselves leave the hyphen out (평양, 강원).
fn after_ng(vow: char) -> bool {
    !vowel_rr(vow).starts_with(['y', 'w'])
}

fn rr_word(p: &[Syl], hyphen: bool, out: &mut String) {
    for (i, s) in p.iter().enumerate() {
        let prev = if i > 0 { Some(&p[i - 1]) } else { None };
        let prev_fin = prev.and_then(|x| x.fin.first().copied());
        if hyphen {
            let ambiguous = match (prev, prev_fin, s.ini) {
                (Some(x), None, None) => vowels_run_together(x.vow, s.vow),
                (_, Some('ㅇ'), None) => after_ng(s.vow),
                (_, Some('ㄴ'), Some('ㄱ')) => true,
                // 식칼 sik-kal, not 시깔.
                (_, Some('ㄱ'), Some('ㅋ')) | (_, Some('ㄷ'), Some('ㅌ')) | (_, Some('ㅂ'), Some('ㅍ')) => true,
                _ => false,
            };
            if ambiguous {
                out.push('-');
            }
        }
        if let Some(c) = s.ini {
            out.push_str(match c {
                'ㄹ' if prev_fin == Some('ㄹ') => "l",
                'ㄹ' => "r",
                c => rr_letter(c),
            });
        }
        out.push_str(vowel_rr(s.vow));
        if let Some(&f) = s.fin.first() {
            out.push_str(coda_roman(f));
        }
    }
}

/// The consonant letters of chapter 2, with ㄱ ㄷ ㅂ ㄹ always g d b l.
fn rr_letter(c: char) -> &'static str {
    match c {
        'ㄱ' => "g",
        'ㄲ' => "kk",
        'ㄴ' => "n",
        'ㄷ' => "d",
        'ㄸ' => "tt",
        'ㄹ' => "l",
        'ㅁ' => "m",
        'ㅂ' => "b",
        'ㅃ' => "pp",
        'ㅅ' => "s",
        'ㅆ' => "ss",
        'ㅇ' => "ng",
        'ㅈ' => "j",
        'ㅉ' => "jj",
        'ㅊ' => "ch",
        'ㅋ' => "k",
        'ㅌ' => "t",
        'ㅍ' => "p",
        _ => "h",
    }
}

/// Chapter 3 clause 8: by spelling, with a hyphen for the silent ㅇ and where
/// two equal letters meet (있습니다 iss-seubnida), so the Hangul can be restored.
fn rr_spelling(w: &[Syl], out: &mut String) {
    for (i, s) in w.iter().enumerate() {
        let onset = s.ini.map_or("", rr_letter);
        if i > 0 && (onset.is_empty() || (matches!(onset.as_bytes()[0], b's' | b'j' | b'k' | b't' | b'p') && out.ends_with(&onset[..1]))) {
            out.push('-');
        }
        out.push_str(onset);
        out.push_str(vowel_rr(s.vow));
        for &c in &s.fin {
            out.push_str(rr_letter(c));
        }
    }
}

fn mr_word(p: &[Syl], system: System, out: &mut String) {
    let original = system == System::McCune1939;
    let north = system == System::McCuneNorth;
    let south = !original && !north;
    for (i, s) in p.iter().enumerate() {
        let prev = if i > 0 { Some(&p[i - 1]) } else { None };
        let prev_fin = prev.and_then(|x| x.fin.first().copied());
        // 가에 and 개, 고에 and 괴 look alike.
        let e_apart = s.ini.is_none()
            && s.vow == 'ㅔ'
            && prev.is_some_and(|x| x.fin.is_empty() && matches!(x.vow, 'ㅏ' | 'ㅑ' | 'ㅘ' | 'ㅗ'));
        if prev_fin == Some('ㄴ') && s.ini == Some('ㄱ') {
            out.push(if original { '\'' } else { '-' }); // han'guk, not hanguk (ㅇ+ㄱ)
        } else if !original && (e_apart || (prev_fin == Some('ㅇ') && s.ini.is_none() && after_ng(s.vow))) {
            out.push('-');
        }
        // Plain stops are voiced after a vowel or a sonorant coda.
        let voiced = prev.is_some() && matches!(prev_fin, None | Some('ㄴ' | 'ㄹ' | 'ㅁ' | 'ㅇ'));
        if let Some(c) = s.ini {
            out.push_str(match c {
                'ㄱ' if voiced => "g",
                'ㄱ' => "k",
                'ㄷ' if voiced => "d",
                'ㄷ' => "t",
                'ㅂ' if voiced => "b",
                'ㅂ' => "p",
                'ㅈ' if voiced || north => "j",
                'ㅈ' => "ch",
                'ㄲ' => "kk",
                'ㄸ' => "tt",
                'ㅃ' => "pp",
                'ㅆ' => "ss",
                'ㅉ' if north => "jj",
                'ㅉ' => "tch",
                'ㅊ' if north => "ch",
                'ㅋ' if north => "kh",
                'ㅌ' if north => "th",
                'ㅍ' if north => "ph",
                'ㅊ' => "ch'",
                'ㅋ' => "k'",
                'ㅌ' => "t'",
                'ㅍ' => "p'",
                'ㅅ' if (original && s.vow == 'ㅟ') || (south && s.vow == 'ㅣ') => "sh",
                'ㅅ' => "s",
                'ㄴ' => "n",
                'ㅁ' => "m",
                'ㄹ' if prev_fin == Some('ㄹ') && !north => "l",
                'ㄹ' => "r",
                _ => "h",
            });
        }
        out.push_str(match s.vow {
            'ㅔ' if original && e_apart => "ë",
            'ㅝ' if south => "wo",
            v => vowel_mr(v),
        });
        if let Some(&f) = s.fin.first() {
            out.push_str(match (f, p.get(i + 1).and_then(|x| x.ini)) {
                // The table of 1939: 발해 parhae, 못살 mossal, 벚꽃 pŏtkkot, 옷때 ottae.
                ('ㄹ', Some('ㅎ')) if original => "r",
                ('ㄷ', Some('ㅅ')) if original => "s",
                ('ㄱ', Some('ㄲ')) | ('ㄷ', Some('ㄸ' | 'ㅆ' | 'ㅉ')) | ('ㅂ', Some('ㅃ')) if original => "",
                _ => coda_roman(f),
            });
        }
    }
}

/// Clause 8 of 1984 lets the breves and apostrophes go.
fn without_marks(s: &str) -> String {
    s.chars()
        .filter(|&c| c != '\'')
        .map(|c| match c {
            'ŏ' => 'o',
            'ŭ' => 'u',
            c => c,
        })
        .collect()
}

fn yale_initial(c: char) -> &'static str {
    match c {
        'ㄱ' => "k",
        'ㄲ' => "kk",
        'ㄴ' => "n",
        'ㄷ' => "t",
        'ㄸ' => "tt",
        'ㄹ' => "l",
        'ㅁ' => "m",
        'ㅂ' => "p",
        'ㅃ' => "pp",
        'ㅅ' => "s",
        'ㅆ' => "ss",
        'ㅈ' => "c",
        'ㅉ' => "cc",
        'ㅊ' => "ch",
        'ㅋ' => "kh",
        'ㅌ' => "th",
        'ㅍ' => "ph",
        'ㅎ' => "h",
        _ => "ng",
    }
}

fn yale_vowel(v: char, ini: Option<char>, short: bool) -> &'static str {
    match v {
        'ㅏ' => "a",
        'ㅐ' => "ay",
        'ㅑ' => "ya",
        'ㅒ' => "yay",
        'ㅓ' => "e",
        'ㅔ' => "ey",
        'ㅕ' => "ye",
        'ㅖ' => "yey",
        'ㅗ' => "o",
        'ㅘ' => "wa",
        'ㅙ' => "way",
        'ㅚ' => "oy",
        'ㅛ' => "yo",
        'ㅜ' if short && matches!(ini, Some('ㅁ' | 'ㅂ' | 'ㅃ' | 'ㅍ')) => "u",
        'ㅜ' => "wu",
        'ㅝ' => "we",
        'ㅞ' => "wey",
        'ㅟ' => "wi",
        'ㅠ' => "yu",
        'ㅡ' => "u",
        'ㅢ' => "uy",
        _ => "i",
    }
}

fn yale_word(w: &[Syl], short: bool, out: &mut String) {
    let mut prev_coda = String::new();
    for s in w {
        let onset = s.ini.map(yale_initial).unwrap_or("");
        // Mark the syllable boundary where the letters could be regrouped:
        // a coda before a vowel (늙은 nulk.un) or a coda + onset that reads
        // as one consonant (박하 pak.ha, 학교 hak.kyo).
        if !prev_coda.is_empty() {
            let last = prev_coda.chars().last().unwrap();
            let first = onset.chars().next();
            let ambiguous = match first {
                None => true,
                Some('h') => matches!(last, 'k' | 't' | 'p' | 'c'),
                Some(f) => f == last && matches!(f, 'k' | 't' | 'p' | 'c' | 's'),
            };
            if ambiguous {
                out.push('.');
            }
        }
        out.push_str(onset);
        out.push_str(yale_vowel(s.vow, s.ini, short));
        prev_coda.clear();
        for c in &s.fin {
            prev_coda.push_str(yale_initial(*c));
        }
        out.push_str(&prev_coda);
    }
}

/// Romanize `text`: Hangul syllables are transcribed, everything else is kept.
pub fn romanize(text: &str, system: System) -> String {
    let mut out = String::with_capacity(text.len() * 2);
    let mut run: Vec<char> = Vec::new();
    let flush = |run: &mut Vec<char>, out: &mut String| {
        if run.is_empty() {
            return;
        }
        let spelled = || -> Vec<Syl> { run.iter().copied().filter_map(to_syl).collect() };
        match system {
            System::Revised => rr_word(&pronounce(run, system), false, out),
            System::RevisedHyphen => rr_word(&pronounce(run, system), true, out),
            System::RevisedSpelling => rr_spelling(&spelled(), out),
            System::McCune1939 | System::McCune1984 | System::McCuneNorth => mr_word(&pronounce(run, system), system, out),
            System::McCune1984Plain => {
                let mut word = String::new();
                mr_word(&pronounce(run, System::McCune1984), System::McCune1984, &mut word);
                out.push_str(&without_marks(&word));
            }
            System::Yale => yale_word(&spelled(), false, out),
            System::YaleShort => yale_word(&spelled(), true, out),
        }
        run.clear();
    };
    for c in text.chars() {
        if to_syl(c).is_some() {
            run.push(c);
        } else {
            flush(&mut run, &mut out);
            out.push(c);
        }
    }
    flush(&mut run, &mut out);
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check(system: System, cases: &[(&str, &str)]) {
        for (hangul, want) in cases {
            assert_eq!(romanize(hangul, system), *want, "{system:?} {hangul}");
        }
    }

    #[test]
    fn revised_romanization() {
        check(
            System::Revised,
            &[
                ("안녕하세요", "annyeonghaseyo"),
                ("한국", "hanguk"),
                ("부산", "busan"),
                ("서울", "seoul"),
                ("김치", "gimchi"),
                ("학교", "hakgyo"),
                ("한글", "hangeul"),
                ("신라", "silla"),
                ("종로", "jongno"),
                ("독립문", "dongnimmun"),
                ("왕십리", "wangsimni"),
                ("설날", "seollal"),
                ("백마", "baengma"),
                ("국물", "gungmul"),
                ("같이", "gachi"),
                ("굳이", "guji"),
                ("좋다", "jota"),
                ("좋아", "joa"),
                ("않아", "ana"),
                ("닫히다", "dachida"),
                ("밝히다", "balkida"),
                ("값이", "gapsi"),
                ("없어요", "eopseoyo"),
                ("좋습니다", "joseumnida"),
                ("읽다", "ikda"),
                ("맑게", "malge"),
                ("의사", "uisa"),
                ("학교에 간다", "hakgyoe ganda"),
            ],
        );
    }

    /// The examples printed in the standard itself, less those that need word
    /// structure (학여울 hangnyeoul, 알약 allyak, 신문로 sinmunno).
    #[test]
    fn revised_official_examples() {
        check(
            System::Revised,
            &[
                ("구미", "gumi"), ("영동", "yeongdong"), ("백암", "baegam"), ("옥천", "okcheon"), ("합덕", "hapdeok"),
                ("호법", "hobeop"), ("월곶", "wolgot"), ("벚꽃", "beotkkot"), ("한밭", "hanbat"), ("구리", "guri"),
                ("설악", "seorak"), ("칠곡", "chilgok"), ("임실", "imsil"), ("울릉", "ulleung"), ("대관령", "daegwallyeong"),
                ("백마", "baengma"), ("종로", "jongno"), ("왕십리", "wangsimni"), ("별내", "byeollae"),
                ("신라", "silla"), ("해돋이", "haedoji"), ("같이", "gachi"), ("굳히다", "guchida"), ("좋고", "joko"),
                ("놓다", "nota"), ("잡혀", "japyeo"), ("낳지", "nachi"), ("묵호", "mukho"), ("집현전", "jiphyeonjeon"),
                ("압구정", "apgujeong"), ("낙동강", "nakdonggang"), ("죽변", "jukbyeon"), ("낙성대", "nakseongdae"),
                ("합정", "hapjeong"), ("팔당", "paldang"), ("샛별", "saetbyeol"), ("울산", "ulsan"), ("속리산", "songnisan"),
                ("극락전", "geungnakjeon"), ("독립문", "dongnimmun"), ("오죽헌", "ojukheon"), ("촉석루", "chokseongnu"),
            ],
        );
        check(
            System::RevisedHyphen,
            &[
                ("중앙", "jung-ang"), ("반구대", "ban-gudae"), ("세운", "se-un"), ("해운대", "hae-undae"),
                ("평양", "pyeongyang"), ("강원", "gangwon"), ("구이", "gu-i"), ("아이", "ai"), ("우유", "uyu"),
                ("식칼", "sik-kal"), ("중앙로", "jung-angno"), ("안녕하세요", "annyeonghaseyo"),
            ],
        );
        check(
            System::RevisedSpelling,
            &[
                ("집", "jib"), ("짚", "jip"), ("밖", "bakk"), ("값", "gabs"), ("붓꽃", "buskkoch"), ("먹는", "meogneun"),
                ("독립", "doglib"), ("문리", "munli"), ("물엿", "mul-yeos"), ("굳이", "gud-i"), ("좋다", "johda"),
                ("가곡", "gagog"), ("조랑말", "jolangmal"), ("없었습니다", "eobs-eoss-seubnida"), ("아이", "a-i"),
                ("중앙로", "jung-anglo"), ("맛살", "mas-sal"), ("마쌀", "massal"),
            ],
        );
    }

    /// Verbs and adjectives fuse ㅎ with the stop before it, nouns do not.
    #[test]
    fn revised_h_in_nouns() {
        check(
            System::Revised,
            &[
                ("북한", "bukhan"), ("축하합니다", "chukhahamnida"), ("입학", "iphak"), ("백화점", "baekhwajeom"),
                ("역할", "yeokhal"), ("복합", "bokhap"), ("꽃향기", "kkothyanggi"), ("착한", "chakan"), ("못하다", "motada"),
                ("급히", "geupi"), ("시작합니다", "sijakamnida"), ("닫혀", "dachyeo"), ("앉히다", "anchida"), ("맞혔다", "machyeotda"),
            ],
        );
    }

    /// Where the variants part: examples from the papers and guidelines.
    #[test]
    fn mccune_reischauer_variants() {
        for (hangul, original, south, plain, north) in [
            ("신촌", "sinch'on", "shinch'on", "shinchon", "sinchon"),
            ("시장", "sijang", "shijang", "shijang", "sijang"),
            ("쉽다", "shwipta", "swipta", "swipta", "swipta"),
            ("소원", "sowŏn", "sowon", "sowon", "sowŏn"),
            ("연구", "yŏn'gu", "yŏn-gu", "yon-gu", "yŏn-gu"),
            ("영어", "yŏngŏ", "yŏng-ŏ", "yong-o", "yŏng-ŏ"),
            ("평양", "p'yŏngyang", "p'yŏngyang", "pyongyang", "phyŏngyang"),
            ("회사에서", "hoesaësŏ", "hoesa-esŏ", "hoesa-eso", "hoesa-esŏ"),
            ("차고에", "ch'agoë", "ch'ago-e", "chago-e", "chago-e"),
            ("발해", "parhae", "palhae", "palhae", "palhae"),
            ("낙하산", "nakhasan", "nak'asan", "nakasan", "nakhasan"),
            ("못하다", "mothada", "mot'ada", "motada", "mothada"),
            ("곱하기", "kophagi", "kop'agi", "kopagi", "kophagi"),
            ("앉히다", "anch'ida", "anch'ida", "anchida", "anchida"),
            ("주체", "chuch'e", "chuch'e", "chuche", "juche"),
            ("편지", "p'yŏnji", "p'yŏnji", "pyonji", "phyŏnji"),
            ("안쪽", "antchok", "antchok", "antchok", "anjjok"),
            ("빨리", "ppalli", "ppalli", "ppalli", "ppalri"),
            ("목란", "mongnan", "mongnan", "mongnan", "mongran"),
            ("독립", "tongnip", "tongnip", "tongnip", "tongrip"),
            ("은률", "ŭllyul", "ŭllyul", "ullyul", "ŭnryul"),
            ("압록강", "amnokkang", "amnokkang", "amnokkang", "amrokkang"),
        ] {
            assert_eq!(romanize(hangul, System::McCune1939), original, "1939 {hangul}");
            assert_eq!(romanize(hangul, System::McCune1984), south, "1984 {hangul}");
            assert_eq!(romanize(hangul, System::McCune1984Plain), plain, "1984 plain {hangul}");
            assert_eq!(romanize(hangul, System::McCuneNorth), north, "north {hangul}");
        }
        check(
            System::McCune1984,
            &[
                ("가구", "kagu"), ("바둑", "paduk"), ("갈비", "kalbi"), ("제주", "cheju"), ("담배", "tambae"),
                ("받침", "patch'im"), ("시루", "shiru"), ("상표", "sangp'yo"), ("물건", "mulgŏn"), ("진달래", "chindallae"),
                ("부엌문", "puŏngmun"), ("낚는다", "nangnŭnda"), ("갚는다", "kamnŭnda"), ("심리", "shimni"), ("압력", "amnyŏk"),
                ("굳이", "kuji"), ("국화", "kuk'wa"), ("밝히다", "palk'ida"), ("맞히다", "mach'ida"), ("작두", "chaktu"),
                ("장이", "chang-i"), ("종로에", "chongno-e"), ("경복궁", "kyŏngbokkung"), ("오죽헌", "ojuk'ŏn"),
            ],
        );
        check(
            System::McCuneNorth,
            &[
                ("칠보산", "chilbosan"), ("곡산", "koksan"), ("앞산", "apsan"), ("삿갓봉", "satkatpong"), ("울산", "ulsan"),
                ("닭섬", "taksŏm"), ("붉은", "pulgŭn"), ("앉은", "anjŭn"), ("백마산", "paengmasan"), ("꽃마을", "kkonmaŭl"),
                ("판교", "phan-gyo"), ("방어동", "pang-ŏdong"), ("평성시", "phyŏngsŏngsi"),
            ],
        );
        check(
            System::McCune1939,
            &[
                ("촬영", "ch'waryŏng"), ("낟알", "nadal"), ("웃어라", "usŏra"), ("앉아", "anja"), ("읊어", "ŭlp'ŏ"),
                ("속히", "sokhi"), ("많네", "manne"), ("끓고", "kkŭlk'o"), ("굳히다", "kuch'ida"), ("없어", "ŏpsŏ"),
                ("못살", "mossal"), ("학교에", "hakkyoe"),
            ],
        );
    }

    #[test]
    fn mccune_reischauer() {
        check(
            System::McCune1939,
            &[
                ("안녕하세요", "annyŏnghaseyo"),
                ("한국", "han'guk"),
                ("대한민국", "taehanmin'guk"),
                ("한글", "han'gŭl"),
                ("부산", "pusan"),
                ("대구", "taegu"),
                ("서울", "sŏul"),
                ("김치", "kimch'i"),
                ("학교", "hakkyo"),
                ("독립문", "tongnimmun"),
                ("신라", "silla"),
                ("종로", "chongno"),
                ("같이", "kach'i"),
                ("좋다", "chot'a"),
                ("설날", "sŏllal"),
                ("경상북도", "kyŏngsangbukto"),
                ("쉬다", "shwida"),
                ("가에", "kaë"),
            ],
        );
    }

    #[test]
    fn yale() {
        check(
            System::Yale,
            &[
                ("한글", "hankul"),
                ("서울", "sewul"),
                ("부산", "pwusan"),
                ("김치", "kimchi"),
                ("늙은", "nulk.un"),
                ("같이", "kath.i"),
                ("안녕하세요", "annyenghaseyyo"),
                ("학교", "hak.kyo"),
                ("박하", "pak.ha"),
                ("꽃", "kkoch"),
                ("의사", "uysa"),
                ("값", "kaps"),
            ],
        );
    }

    #[test]
    fn yale_u_after_labials() {
        for (hangul, full, short) in [
            ("무슨", "mwusun", "musun"),
            ("물", "mwul", "mul"),
            ("부", "pwu", "pu"),
            ("뿌리", "ppwuli", "ppuli"),
            ("풀", "phwul", "phul"),
            // ㅡ after a labial: loanwords and stems in 쁘, 프.
            ("브라질", "pulacil", "pulacil"),
            ("프랑스", "phulangsu", "phulangsu"),
            ("바쁘다", "papputa", "papputa"),
            // Only ㅜ itself is shortened.
            ("뭐", "mwe", "mwe"),
            ("뷔페", "pwiphey", "pwiphey"),
            ("구두", "kwutwu", "kwutwu"),
        ] {
            assert_eq!(romanize(hangul, System::Yale), full, "{hangul}");
            assert_eq!(romanize(hangul, System::YaleShort), short, "{hangul}");
        }
    }

    #[test]
    fn non_hangul_is_kept() {
        assert_eq!(romanize("3개", System::Revised), "3gae");
        assert_eq!(romanize("abc", System::Yale), "abc");
    }
}
