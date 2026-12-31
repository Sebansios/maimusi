//! The user's spacing settings, words and remembered boundaries, and how they
//! decide each gap once the tagger has read the text.
//!
//! Hosts pass them as lines of tab-separated fields:
//! `auxiliaries<TAB>join`, `word<TAB>갓생`, `learned<TAB>할수있다<TAB>할 수 있다`,
//! `term<TAB>category<TAB>mode<TAB>대한 중학교<TAB>대한중학교`.

use super::tagger::{class, Gap};

#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub enum Mode {
    #[default]
    Model,
    Separate,
    Join,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Term {
    category: String,
    /// `None` follows the setting of the category.
    mode: Option<Mode>,
    spaced: String,
    joined: String,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Rules {
    pub enabled: bool,
    pub keep_typed_spaces: bool,
    pub auxiliaries: Mode,
    /// `auxiliaries = join_all`: also join where 제47항 does not allow it.
    pub join_every_auxiliary: bool,
    pub compound: Mode,
    pub number_units: Mode,
    pub date_units: Mode,
    pub time_units: Mode,
    pub ordinals: Mode,
    pub short_words: Mode,
    pub proper: Mode,
    pub technical: Mode,
    pub ambiguous_names: Mode,
    pub standard_large_numbers: bool,
    pub terms: Vec<Term>,
    /// Never split inside.
    pub words: Vec<String>,
    /// Boundaries the user corrected by hand, with spaces.
    pub learned: Vec<String>,
}

impl Default for Rules {
    fn default() -> Rules {
        let terms = [
            ("proper", "대한 중학교", "대한중학교"),
            ("proper", "한국 대학교 사범 대학", "한국대학교 사범대학"),
            ("proper", "국립 중앙 박물관", "국립중앙박물관"),
            ("technical", "만성 골수성 백혈병", "만성골수성백혈병"),
            ("technical", "중거리 탄도 유도탄", "중거리탄도유도탄"),
            ("technical", "교양 교육", "교양교육"),
            ("technical", "교육 기관", "교육기관"),
            ("technical", "국제 학회", "국제학회"),
        ];
        Rules {
            enabled: true,
            keep_typed_spaces: true,
            auxiliaries: Mode::Separate,
            join_every_auxiliary: false,
            compound: Mode::Model,
            number_units: Mode::Model,
            date_units: Mode::Model,
            time_units: Mode::Model,
            ordinals: Mode::Model,
            short_words: Mode::Separate,
            proper: Mode::Model,
            technical: Mode::Model,
            ambiguous_names: Mode::Model,
            standard_large_numbers: true,
            terms: terms
                .map(|(c, s, j)| Term { category: c.into(), mode: None, spaced: s.into(), joined: j.into() })
                .to_vec(),
            words: Vec::new(),
            learned: Vec::new(),
        }
    }
}

const DATES: &[&str] = &["년", "월", "일"];
const TIMES: &[&str] = &["시", "분", "초"];
const ORDINALS: &[&str] = &["학년", "층", "과", "장", "절", "항", "조", "호", "동", "번", "실", "대대"];
const COUNTERS: &[&str] = &[
    "개", "명", "분", "마리", "대", "자루", "벌", "켤레", "권", "장", "통", "병", "잔", "그루", "채", "척", "살", "세",
    "배", "회", "번", "원", "달러", "엔", "위안", "유로", "미터", "센티미터", "밀리미터", "킬로미터", "그램", "킬로그램",
    "톤", "리터", "밀리리터", "평", "제곱미터", "퍼센트", "바이트", "킬로바이트", "메가바이트", "기가바이트",
    "테라바이트", "비트", "볼트", "와트", "암페어", "헤르츠", "파스칼", "줄", "칼로리", "도", "시간", "일", "주",
    "개월", "달", "년",
];
const NUMERALS: &str = "영공일이삼사오육칠팔구십백천만억조경";

/// Coarse tags of tools/spacing/common.py used here.
mod tag {
    pub const NOUNS: std::ops::RangeInclusive<u8> = 1..=3;
    pub const BOUND_NOUN: u8 = 3;
    pub const NUMERAL: u8 = 4;
    pub const PRONOUN: u8 = 5;
    pub const DIGITS: u8 = 7;
    pub const VERBS: std::ops::RangeInclusive<u8> = 8..=10;
    pub const DETERMINER: u8 = 12;
    pub const ADVERB: u8 = 13;
    /// A syllable that holds a stem and its ending (봐, 볼) is tagged as the ending.
    pub const ENDINGS: std::ops::RangeInclusive<u8> = 17..=21;
    pub const VERB_SUFFIX: u8 = 24;
}

fn mode(s: &str) -> Option<Mode> {
    Some(match s {
        "model" => Mode::Model,
        "separate" => Mode::Separate,
        "join" => Mode::Join,
        _ => return None,
    })
}

fn squeezed(s: &str) -> String {
    s.chars().filter(|&c| c != ' ').collect()
}

impl Rules {
    /// Unknown or malformed lines are skipped, so one bad word in the user's
    /// wordbook never switches the other settings off.
    pub fn parse(text: &str) -> Rules {
        let mut rules = Rules::default();
        for line in text.lines() {
            let fields: Vec<&str> = line.split('\t').collect();
            match fields[..] {
                ["word", w] if usable(w) => rules.words.push(w.to_string()),
                ["learned", compact, spaced]
                    if usable(compact) && squeezed(spaced) == compact && spaced.trim() == spaced && !spaced.contains("  ") =>
                {
                    rules.learned.push(spaced.to_string())
                }
                ["term", category, m, spaced, joined]
                    if !squeezed(spaced).is_empty() && squeezed(spaced) == squeezed(joined) && (m == "inherit" || mode(m).is_some()) =>
                {
                    rules.terms.retain(|t| squeezed(&t.spaced) != squeezed(spaced));
                    rules.terms.push(Term {
                        category: category.into(),
                        mode: mode(m),
                        spaced: spaced.into(),
                        joined: joined.into(),
                    });
                }
                [key, value] => rules.set(key, value),
                _ => {}
            }
        }
        rules
    }

    fn set(&mut self, key: &str, value: &str) {
        match key {
            "enabled" => self.enabled = value != "false",
            "existing_spaces" => self.keep_typed_spaces = value != "normalize",
            "large_numbers" => self.standard_large_numbers = value != "model",
            "auxiliaries" if value == "join_all" => (self.auxiliaries, self.join_every_auxiliary) = (Mode::Join, true),
            _ => {
                let slot = match key {
                    "auxiliaries" => &mut self.auxiliaries,
                    "compound" => &mut self.compound,
                    "number_units" => &mut self.number_units,
                    "date_units" => &mut self.date_units,
                    "time_units" => &mut self.time_units,
                    "ordinals" => &mut self.ordinals,
                    "short_words" => &mut self.short_words,
                    "proper" => &mut self.proper,
                    "technical" => &mut self.technical,
                    "ambiguous_names" => &mut self.ambiguous_names,
                    _ => return,
                };
                let Some(m) = mode(value) else { return };
                *slot = m;
                if key == "auxiliaries" {
                    self.join_every_auxiliary = false;
                }
            }
        }
    }

    fn term_mode(&self, term: &Term) -> Mode {
        term.mode.unwrap_or(match term.category.as_str() {
            "proper" => self.proper,
            "technical" => self.technical,
            "ambiguous_names" => self.ambiguous_names,
            "compound" => self.compound,
            _ => Mode::Model,
        })
    }

    /// Decide the gap in front of every letter. `typed` holds the user's own
    /// spaces, which are always kept; `classes_of` looks a word up.
    pub fn decide(&self, t: &[char], typed: &[bool], gaps: &[Gap], classes_of: impl Fn(&str) -> u16) -> Vec<bool> {
        let n = t.len();
        let open: Vec<bool> = (0..n).map(|i| i > 0 && (may_split(t[i - 1], t[i]) || i > 1 && starts_clause(t[i - 2], t[i - 1], t[i]))).collect();
        let mut cut: Vec<bool> = (0..n).map(|i| open[i] && self.gap(t, gaps, i, &classes_of)).collect();
        join_fixed_words(t, &mut cut, &classes_of);
        apply_phrases(t, &mut cut, AS_LISTED, |s| {
            is_particle(s) || continues_noun(s) || ["쯤", "면", "나", "이면", "이나"].contains(&s)
        });
        part_owner_from_thing(t, &mut cut);
        if self.compound == Mode::Join {
            join_dictionary_nouns(t, gaps, &mut cut, &classes_of);
        }
        if self.standard_large_numbers {
            space_large_numbers(t, gaps, &mut cut);
        }
        if self.short_words == Mode::Join {
            join_short_words(t, gaps, &mut cut);
        }
        let keep = |cut: &mut Vec<bool>| cut.iter_mut().zip(typed).for_each(|(c, &u)| *c |= u);
        keep(&mut cut);
        let terms: Vec<&str> = self
            .terms
            .iter()
            .filter_map(|term| match self.term_mode(term) {
                Mode::Model => None,
                Mode::Separate => Some(term.spaced.as_str()),
                Mode::Join => Some(term.joined.as_str()),
            })
            .collect();
        apply_phrases(t, &mut cut, &terms, is_particle);
        let own: Vec<&str> = self.words.iter().chain(&self.learned).map(String::as_str).collect();
        apply_phrases(t, &mut cut, &own, |s| is_particle(s) || continues_noun(s));
        keep(&mut cut);
        cut
    }

    fn gap(&self, t: &[char], gaps: &[Gap], i: usize, classes_of: &impl Fn(&str) -> u16) -> bool {
        let gap = &gaps[i];
        if super::ends_clause(t[i - 1]) {
            // 간다.그리고 -> 간다. 그리고, 갔고,3월 -> 갔고, 3월, but 1,000원 stays.
            return !(t[i - 1] == ',' && i > 1 && t[i - 2].is_ascii_digit());
        }
        if beside_mark(t[i - 1], t[i]) {
            return gap.space > 0.5;
        }
        if inside_whole_verb(t, gaps, i, classes_of) {
            return false;
        }
        if let Some(space) = by_grammar(t, gaps, i, classes_of) {
            return space;
        }
        // 제47항: 먹고 싶어 하다. After a phrase this 하다 is a word of its own.
        if i > 1 && t[i - 2] == '싶' && t[i - 1] == '어' && "하해했한할함합".contains(t[i]) {
            return !self.join_every_auxiliary;
        }
        let model = gap.space > 0.5;
        let by = |m: Mode| match m {
            Mode::Model => model,
            Mode::Separate => true,
            Mode::Join => false,
        };
        if gap.auxiliary + gap.strict_auxiliary > 0.5 {
            // 제47항: joining is allowed only where the tagger and the dictionary say so.
            let strict = !self.join_every_auxiliary
                && (gap.strict_auxiliary > gap.auxiliary || after_auxiliary(gaps, i) || after_long_verb(t, gaps, i, classes_of));
            return by(if strict { Mode::Separate } else { self.auxiliaries });
        }
        if gap.unit > 0.5 {
            if let Some(m) = self.unit_mode(t, i) {
                return by(m);
            }
        }
        if gap.compound > 0.5 && self.compound == Mode::Separate {
            return true;
        }
        model
    }

    fn unit_mode(&self, t: &[char], i: usize) -> Option<Mode> {
        let digits = t[i - 1].is_ascii_digit();
        let longest = |list: &[&str]| {
            list.iter().filter(|u| u.chars().enumerate().all(|(k, c)| t.get(i + k) == Some(&c))).map(|u| u.chars().count()).max().unwrap_or(0)
        };
        let (date, time, ordinal, counter) = (longest(DATES), longest(TIMES), longest(ORDINALS), longest(COUNTERS));
        let best = date.max(time).max(ordinal).max(counter);
        if best == 0 {
            None
        } else if date == best && digits {
            Some(self.date_units)
        } else if time == best && (digits || t[i] != '분') {
            Some(self.time_units)
        } else if ordinal == best {
            Some(self.ordinals)
        } else if digits {
            Some(self.number_units)
        } else {
            None
        }
    }
}

/// Spaced as the dictionary lists them, whichever way people write them.
const AS_LISTED: &[&str] = &[
    "이번 주", "다음 주", "저번 주", "이번 달", "다음 달", "저번 달", "이번 화", "다음 화", "저번 화", "지난주", "지난달", "그다음", "그중",
    "다음 날", "마지막 날", "다음 편", "하루 종일",
];

/// Places where one syllable and its neighbours settle the answer.
fn by_grammar(t: &[char], gaps: &[Gap], i: usize, classes_of: &impl Fn(&str) -> u16) -> Option<bool> {
    let gap = &gaps[i];
    let next = t.get(i + 1).copied().filter(|&c| hangul(c));
    match t[i] {
        // The endings -ㄹ게(요), -ㄹ걸(요) close a clause; 할 게 많아 goes on.
        '게' | '걸' if without_final(t[i - 1], &[8]).is_some() => match next {
            Some('요') => Some(false),
            None if t[i] == '게' || gap.space < 0.85 => Some(false),
            _ => None,
        },
        // One letter left over from a syllable: 가ㄴ, 네ㅔ. Two or more are a word: 이거 ㄹㅇ.
        c if jamo(c) && hangul(t[i - 1]) && !t.get(i + 1).copied().is_some_and(jamo) => Some(false),
        // Nouns after a noun or a stretch of time: 공부 중, 3년 전에. 부재중 is tagged as one noun.
        '중' if gap.tag == tag::BOUND_NOUN && i > 1 && gaps[i - 1].space < 0.5 && tag::NOUNS.contains(&gaps[i - 1].tag) => Some(true),
        '전' | '후' | '뒤' if next.is_none_or(|c| "에이부까의쯤".contains(c)) && after_counted_time(t, i) => Some(true),
        // An adverb is a word of its own: 생각 좀 해봐, but 강시좀비.
        '좀' if gap.tag == tag::ADVERB && next != Some('비') => Some(true),
        // -긴 하다: 되긴 해, 예쁘긴 한데, but 요긴하다.
        '해' | '했' | '하' | '한' | '할' | '함' | '합' if i > 1 && t[i - 1] == '긴' && gaps[i - 1].space < 0.5 && t[i - 2] != '요' => Some(true),
        // -다 보니, -다 보면: 듣다 보니. 쳐다보니 is a verb of its own.
        '보' if i > 1 && t[i - 1] == '다' && next.is_some_and(|c| "니면".contains(c)) && gaps[i - 1].space < 0.5 && !"내쳐려다라아너겨".contains(t[i - 2]) => Some(true),
        // 작년 것을, 엄마 것도, but 이것, 날것 and 별것 are listed.
        '것' if gap.tag == tag::BOUND_NOUN && classes_of(&format!("{}것", word_before(t, gaps, i))) == 0 => Some(true),
        // The dictionary lists 끊임없이 and 상관없이; 생각 없이 is two words.
        '없' if next == Some('이') && hangul(t[i - 1]) && classes_of(&format!("{}없이", word_before(t, gaps, i))) == 0 => Some(true),
        // 내일 같이 가자. After a likeness it is a particle: 새벽같이, 소같이.
        '같' if next == Some('이') && ["내일", "모레", "이따", "점심", "저녁"].contains(&word_before(t, gaps, i).as_str()) => Some(true),
        // 니 뭐 하노. 뭐하다 is a word of its own only in 좀 뭐하다, 말하기 뭐하다.
        '하' | '해' | '했' | '할' | '합' if t[i - 1] == '뭐' && (i == 1 || gaps[i - 1].space > 0.5 && !"좀기".contains(t[i - 2]) && t.get(i.wrapping_sub(3)) != Some(&'기')) => Some(true),
        // 잘되다 is one verb: 일이 잘돼 간다.
        '되' | '돼' | '된' | '될' | '됐' | '됨' | '됩' if t[i - 1] == '잘' && (i == 1 || gaps[i - 1].space > 0.5 || !hangul(t[i - 2])) => Some(false),
        // 한번 해 봐, 밥 한번 먹자: trying something, not counting.
        '번' if t[i - 1] == '한' && tries_once(t, gaps, i) => Some(false),
        _ => None,
    }
}

/// The Hangul word that ends in front of `end`, as the model spaces it.
fn word_before(t: &[char], gaps: &[Gap], end: usize) -> String {
    let start = (0..=end).rev().find(|&k| k == 0 || !hangul(t[k - 1]) || k < end && gaps[k].space > 0.5).unwrap_or(0);
    t[start..end].iter().collect()
}

/// 한번 at `i` goes with a proposal or an attempt: 한번 먹어 봐, 다시 한번,
/// 언제 한번 보자. A count has its own signs: 하루에 한 번, 딱 한 번, 한 번 더.
fn tries_once(t: &[char], gaps: &[Gap], i: usize) -> bool {
    let before = word_before(t, gaps, i - 1);
    if before == "다시" {
        return t.get(i + 1).is_none_or(|&c| c != '만' && c != '도');
    }
    const COUNTED: &[&str] = &["딱", "단", "또", "겨우", "오직", "하루에", "일주일에", "주에", "달에", "년에", "번에", "매일", "매주"];
    if COUNTED.iter().any(|w| before.ends_with(w)) || !gaps.get(i + 1).is_some_and(|g| g.space > 0.5) {
        return false;
    }
    let clause: Vec<char> = t[i + 1..].iter().copied().take(10).take_while(|&c| hangul(c)).collect();
    if matches!(clause.first(), None | Some('더' | '씩' | '만' | '도' | '에' | '정')) {
        return false;
    }
    let text: String = clause.iter().collect();
    // -어 보다 in the present or as a plan; 가 봤다 may well count.
    let attempt = (i + 2..t.len().min(i + 9)).any(|k| {
        gaps[k].auxiliary + gaps[k].strict_auxiliary > 0.5 && "보봐볼봅".contains(t[k]) && !t[k..].starts_with(&['본', '적'])
    });
    let plan = ["자", "게", "래", "까"].iter().any(|e| {
        let end = text.strip_suffix("요").unwrap_or(&text);
        end.ends_with(e) && (*e == "자" || end.chars().rev().nth(1).is_some_and(|c| without_final(c, &[8]).is_some()))
    });
    attempt || plan
}

/// 3년, 10분, 2시간, 6개월 in digits right before `i`.
fn after_counted_time(t: &[char], i: usize) -> bool {
    let digits_before = |unit: &str| {
        let n = unit.chars().count();
        i > n && t[i - n..i].iter().copied().eq(unit.chars()) && t[i - n - 1].is_ascii_digit()
    };
    ["년", "월", "주", "일", "달", "시간", "분", "초", "개월", "주일"].iter().any(|u| digits_before(u))
}

/// 내 거야, 제 거예요, 니 건데: a pronoun and the bound noun 거.
fn part_owner_from_thing(t: &[char], cut: &mut [bool]) {
    const OWNERS: &[&str] = &["우리", "누구", "너희", "저희", "내", "네", "니", "제", "걔", "얘", "쟤"];
    const THINGS: &[&str] = &["거예요", "거에요", "거예여", "거에여", "거잖", "거거든", "건데", "건가", "걸로"];
    // 제거 and 제거하다 are words, so 제 needs one of the longer forms.
    const AFTER_THING: &[&str] = &["", "야", "임", "지", "였", "라고", "라서", "아니", "맞", "도", "는", "만", "랑", "보다", "처럼"];
    for a in 0..t.len() {
        if a > 0 && !cut[a] && prose(t[a - 1]) {
            continue;
        }
        let rest: String = t[a..].iter().take(8).collect();
        let Some(owner) = OWNERS.iter().find(|o| rest.starts_with(**o)) else { continue };
        let at = a + owner.chars().count();
        let end = next_cut(t, cut, at + 1);
        let word: String = t[at.min(end)..end].iter().take_while(|&&c| hangul(c)).collect();
        let short = word.strip_prefix('거').is_some_and(|w| AFTER_THING.iter().any(|x| if x.is_empty() { w.is_empty() } else { w.starts_with(x) }));
        if at < t.len() && (THINGS.iter().any(|x| word.starts_with(x)) || short && *owner != "제") {
            cut[at] = true;
        }
    }
}

/// 적어둘 만하다: of two auxiliaries in a row only the first may be joined.
fn after_auxiliary(gaps: &[Gap], i: usize) -> bool {
    let auxiliary = |g: &Gap| g.auxiliary + g.strict_auxiliary > 0.5;
    gaps[1..i].iter().rev().find(|g| auxiliary(g) || g.space > 0.5).is_some_and(auxiliary)
}

/// 떠내려가 버렸다, 쓰러질 만하다: the word before `i` is a compound or derived
/// verb of three syllables or more, as the dictionary marks them.
fn after_long_verb(t: &[char], gaps: &[Gap], i: usize, classes_of: &impl Fn(&str) -> u16) -> bool {
    let long = |w: &[char]| w.len() > 2 && classes_of(&w.iter().collect::<String>()) & class::LONG_VERB != 0;
    let start = (0..i).rev().find(|&k| k == 0 || gaps[k].space > 0.5 || !hangul(t[k - 1])).unwrap_or(0);
    (start..i.saturating_sub(2)).any(|k| {
        let word = &t[k..i];
        // The verb as it stands, or its stem under -는, -ㄴ, -ㄹ.
        long(word) || word.split_last().is_some_and(|(&last, stem)| {
            let open = without_final(last, &[4, 8]);
            last == '는' && long(stem) || open.is_some_and(|c| long(&[stem, &[c]].concat()))
        })
    })
}

/// 물어보다, 도와주다, 부탁드리다: one dictionary word, whatever the setting
/// for auxiliaries says. `i` lies where the auxiliary would begin.
fn inside_whole_verb(t: &[char], gaps: &[Gap], i: usize, classes_of: &impl Fn(&str) -> u16) -> bool {
    let tag = gaps[i].tag;
    if !(tag::VERBS.contains(&tag) || tag::ENDINGS.contains(&tag) || tag == tag::VERB_SUFFIX) {
        return false;
    }
    let whole = |w: &[char]| classes_of(&w.iter().collect::<String>()) & class::WHOLE_VERB != 0;
    let begins = |a: usize| a == 0 || gaps[a].space > 0.5 || !hangul(t[a - 1]);
    (i.saturating_sub(6)..i).filter(|&a| begins(a)).any(|a| {
        (i + 1..=t.len().min(i + 3)).filter(|b| b - a > 2).any(|b| {
            let (&last, stem) = t[a..b].split_last().unwrap();
            // 물어봐, 물어봤다, 물어볼, 물어봅니다; 얹혀사는, 얹혀산다 lose the ㄹ of 살.
            let open = without_final(last, &[0, 4, 8, 16, 17, 20]);
            let ends_in = |c: char| whole(&[stem, &[c]].concat());
            whole(&t[a..b]) || open.is_some_and(|c| ends_in(c) || char::from_u32(c as u32 + 8).is_some_and(ends_in))
        })
    })
}

/// The syllable without its final consonant, when that is one of `finals`.
fn without_final(c: char, finals: &[u32]) -> Option<char> {
    let k = (c as u32).checked_sub('가' as u32).filter(|&k| k < 11172)?;
    finals.contains(&(k % 28)).then(|| char::from_u32(c as u32 - k % 28)).flatten()
}

fn usable(w: &str) -> bool {
    let n = w.chars().count();
    let letter = |c: char| c.is_ascii_alphanumeric() || ('가'..='힣').contains(&c);
    (2..=40).contains(&n)
        && w.chars().all(|c| letter(c) || "-·’'".contains(c))
        && w.starts_with(letter)
        && w.ends_with(letter)
}

fn hangul(c: char) -> bool {
    ('가'..='힣').contains(&c)
}

fn jamo(c: char) -> bool {
    ('\u{3131}'..='\u{3163}').contains(&c)
}

fn prose(c: char) -> bool {
    hangul(c) || c.is_ascii_alphanumeric() || jamo(c)
}

/// Gaps that may receive a space at all.
fn may_split(a: char, b: char) -> bool {
    if super::ends_clause(a) {
        return prose(b) && !b.is_ascii_alphanumeric();
    }
    if beside_mark(a, b) {
        return true;
    }
    prose(a) && prose(b)
        && !(a.is_ascii_alphanumeric() && b.is_ascii_alphanumeric())
        // ㅋㅋ, ㅠㅠ follow the word as typed.
        && !"ㅋㅎㅠㅜ".contains(b)
}

/// A number or Latin word after a Korean clause: 갔고,3월 (but 네이버.com).
fn starts_clause(before: char, mark: char, c: char) -> bool {
    hangul(before) && super::ends_clause(mark) && (c.is_ascii_digit() || mark != '.' && c.is_ascii_alphabetic())
}

/// Before an opening mark, or after a closing one, a unit sign or an emoji:
/// 그는“좋다”라고, 30%할인, 와~진짜.
fn beside_mark(a: char, b: char) -> bool {
    const OPEN: &str = "\"'“‘「『《〈<([";
    const CLOSE: &str = "\"'”’」』》〉>)]%‰℃℉~;^♡♥★☆";
    hangul(a) && OPEN.contains(b) || (CLOSE.contains(a) || a >= '\u{1f000}') && hangul(b)
}

/// Case and auxiliary particles that may follow a registered phrase.
pub fn is_particle(s: &str) -> bool {
    /// Nothing follows these.
    const CLOSED: &[&str] = &["은", "는", "이", "가", "을", "를", "의", "도"];
    const CASE: &[&str] = &[
        "으로부터", "에서부터", "에게서", "한테서", "이라고", "이라서", "으로", "라고", "이라", "에게", "한테", "에서",
        "처럼", "만큼", "밖에", "커녕", "보다", "와", "과", "로", "에",
    ];
    /// `s` with one of the options removed, and `s` itself.
    fn strip<'a>(s: &'a str, options: &'a [&'a str]) -> impl Iterator<Item = &'a str> + 'a {
        std::iter::once(s).chain(options.iter().filter_map(move |o| s.strip_prefix(o)))
    }
    s.is_empty()
        || CLOSED.contains(&s)
        || strip(s, CASE).any(|s| {
            strip(s, &["부터", "까지"])
                .any(|s| strip(s, &["만", "조차", "마저"]).any(|s| matches!(s, "" | "은" | "는" | "도")))
        })
}

/// Endings that keep a registered noun one word: 갓생러입니다, 디플로이했다.
fn continues_noun(s: &str) -> bool {
    [
        "입니", "이에요", "예요", "이야", "야", "이다", "이었", "였", "인데", "이네", "이지", "이고", "이며", "들", "님",
        "이라", "라", "임", "이죠", "죠", "이랑", "랑", "이면", "이니", "인가", "인지", "일까", "이거", "이잖", "이구", "이군", "이던",
        "하", "해", "했", "한", "할", "합", "함", "되", "돼", "됐", "된", "될", "됩", "됨",
    ]
    .iter()
    .any(|p| s.starts_with(p))
}

fn next_cut(t: &[char], cut: &[bool], from: usize) -> usize {
    (from..t.len()).find(|&i| cut[i]).unwrap_or(t.len())
}

/// Give registered phrases their own spacing where they begin a word and only
/// an accepted ending follows. Longer phrases claim their place first.
fn apply_phrases(t: &[char], cut: &mut [bool], phrases: &[&str], ending: impl Fn(&str) -> bool) {
    if phrases.is_empty() {
        return;
    }
    let text: String = t.iter().collect();
    let mut active: Vec<(Vec<char>, &str)> =
        phrases.iter().map(|p| (p.chars().filter(|&c| c != ' ').collect::<Vec<_>>(), *p)).filter(|(k, _)| {
            text.contains(&k.iter().collect::<String>())
        }).collect();
    active.sort_by_key(|(k, _)| std::cmp::Reverse(k.len()));
    let before = cut.to_vec();
    let mut taken = vec![false; t.len()];
    for (key, phrase) in active {
        for a in 0..=t.len().saturating_sub(key.len()) {
            let b = a + key.len();
            if t[a..b] != key[..] || a > 0 && !before[a] && t[a - 1].is_alphanumeric() || taken[a..b].iter().any(|&x| x) {
                continue;
            }
            let tail: String = t[b..next_cut(t, &before, b.min(t.len()))].iter().take_while(|&&c| hangul(c)).collect();
            if !tail.is_empty() && !ending(&tail) {
                continue;
            }
            taken[a..b].fill(true);
            cut[a + 1..b].fill(false);
            let mut at = a;
            for c in phrase.chars() {
                if c == ' ' {
                    cut[at] = true;
                } else {
                    at += 1;
                }
            }
        }
    }
}

/// 킹 받네, 답정 너야: close the gaps inside a listed new word.
fn join_fixed_words(t: &[char], cut: &mut [bool], classes_of: &impl Fn(&str) -> u16) {
    const LONGEST: usize = 8;
    for a in 0..t.len() {
        if a > 0 && !cut[a] && prose(t[a - 1]) {
            continue;
        }
        let first = next_cut(t, cut, a + 1);
        for b in (first + 1..=t.len().min(a + LONGEST)).rev() {
            let found = classes_of(&t[a..b].iter().collect::<String>());
            if found & class::FIXED == 0 {
                continue;
            }
            let tail: String = t[b..next_cut(t, cut, b)].iter().take_while(|&&c| hangul(c)).collect();
            let noun = is_particle(&tail) || continues_noun(&tail);
            // 솔까말 난 반대야: an adverb stands alone.
            let alone = found & (class::ADVERB | class::NOUN) == class::ADVERB;
            if noun || alone || found & class::VERB != 0 {
                cut[a + 1..b].fill(false);
                if alone && !noun {
                    cut[b] = true;
                }
                break;
            }
        }
    }
}

/// `compound = join`: close the gaps of a noun run that the dictionary lists
/// as one common noun. A noun phrase (학교 도서관 이용 시간) stays apart.
fn join_dictionary_nouns(t: &[char], gaps: &[Gap], cut: &mut [bool], classes_of: &impl Fn(&str) -> u16) {
    let mut a = 0;
    while a < t.len() {
        // Ends of up to four words connected by noun-noun gaps.
        let mut ends = vec![next_cut(t, cut, a + 1)];
        while ends.len() < 4 {
            let e = *ends.last().unwrap();
            if e >= t.len() || gaps[e].compound <= 0.5 {
                break;
            }
            ends.push(next_cut(t, cut, e + 1));
        }
        let mut next = ends[0];
        'windows: for w in (1..ends.len()).rev() {
            let last = ends[w - 1];
            for b in (last + 1..=ends[w]).rev() {
                let tail: String = t[b..ends[w]].iter().collect();
                let word: String = t[a..b].iter().collect();
                if (is_particle(&tail) || continues_noun(&tail)) && classes_of(&word) & class::NOUN != 0 {
                    cut[a + 1..b].fill(false);
                    next = ends[w];
                    break 'windows;
                }
            }
        }
        a = next;
    }
}

/// 제44항: numbers written in words are spaced by 만 단위.
fn space_large_numbers(t: &[char], gaps: &[Gap], cut: &mut [bool]) {
    let numeral = |i: usize| {
        (t[i].is_ascii_digit() || NUMERALS.contains(t[i])) && matches!(gaps[i].tag, tag::NUMERAL | tag::DIGITS)
    };
    let mut a = 0;
    while a < t.len() {
        if !numeral(a) {
            a += 1;
            continue;
        }
        let b = (a..t.len()).find(|&i| !numeral(i)).unwrap_or(t.len());
        if t[a..b].iter().any(|c| "십백천만억조경".contains(*c)) {
            for i in a + 1..b {
                if !(t[i - 1].is_ascii_digit() && t[i].is_ascii_digit()) {
                    cut[i] = "만억조경".contains(t[i - 1]);
                }
            }
        }
        a = b;
    }
}

/// 제46항: in a run of one-syllable words, join pairs such as 좀 더, 이 새.
fn join_short_words(t: &[char], gaps: &[Gap], cut: &mut [bool]) {
    let mut starts: Vec<usize> = (0..t.len()).filter(|&i| i == 0 || cut[i]).collect();
    starts.push(t.len());
    let single = |k: usize| k + 1 < starts.len() && starts[k + 1] - starts[k] == 1 && hangul(t[starts[k]]);
    let mut used = usize::MAX;
    for k in 0..starts.len() {
        if !single(k) || !single(k + 1) || used == k {
            continue;
        }
        let (l, r) = (starts[k], starts[k + 1]);
        let neighbour = k > 0 && single(k - 1) || single(k + 2);
        let pair = t[l] == '좀' && t[r] == '더'
            || matches!(gaps[l].tag, tag::DETERMINER | tag::PRONOUN) && tag::NOUNS.contains(&gaps[r].tag);
        if neighbour && pair {
            cut[r] = false;
            used = k + 1;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Gaps from a marked sentence: ' ' space, '^' optional auxiliary,
    /// '%' strict auxiliary, '~' noun run, '#' number and unit.
    fn read(marked: &str) -> (Vec<char>, Vec<Gap>) {
        let (mut t, mut gaps, mut next) = (Vec::new(), Vec::new(), Gap::default());
        for c in marked.chars() {
            match c {
                ' ' => next.space = 1.0,
                '^' => (next.space, next.auxiliary) = (0.6, 1.0),
                '%' => (next.space, next.strict_auxiliary) = (0.6, 1.0),
                '~' => (next.space, next.compound) = (0.9, 1.0),
                '#' => (next.space, next.unit) = (0.4, 1.0),
                _ => {
                    t.push(c);
                    if NUMERALS.contains(c) {
                        next.tag = tag::NUMERAL;
                    }
                    if c.is_ascii_digit() {
                        next.tag = tag::DIGITS;
                    }
                    gaps.push(std::mem::take(&mut next));
                }
            }
        }
        (t, gaps)
    }

    fn apply(rules: &str, marked: &str) -> String {
        let (t, gaps) = read(marked);
        let words = |w: &str| match w {
            "교육기관" | "봄비" | "공부방" => class::NOUN,
            "떠내려가" | "쓰러지" | "쓰러져" | "내려가" => class::LONG_VERB,
            "킹받" => class::FIXED | class::VERB,
            "답정너" | "일반인" => class::FIXED,
            "솔까말" => class::FIXED | class::ADVERB,
            _ => 0,
        };
        let cut = Rules::parse(rules).decide(&t, &vec![false; t.len()], &gaps, words);
        t.iter().zip(cut).flat_map(|(&c, s)| s.then_some(' ').into_iter().chain([c])).collect()
    }

    #[test]
    fn auxiliaries_follow_the_setting_except_where_joining_is_wrong() {
        let s = "다 먹어^버렸다 확인해%주세요";
        assert_eq!(apply("", s), "다 먹어 버렸다 확인해 주세요");
        assert_eq!(apply("auxiliaries\tjoin", s), "다 먹어버렸다 확인해 주세요");
    }

    #[test]
    fn every_auxiliary_can_be_joined() {
        let join = |s| apply("auxiliaries\tjoin_all", s);
        assert_eq!(join("다 먹어^버렸다 확인해%주세요"), "다 먹어버렸다 확인해주세요");
        assert_eq!(join("물에 떠내려가^버렸다 쓰러질^만하다 적어^둘%만하다"), "물에 떠내려가버렸다 쓰러질만하다 적어둘만하다");
        assert_eq!(join("먹고 싶어해"), "먹고 싶어해");
        assert_eq!(apply("auxiliaries\tjoin", "먹고 싶어해"), "먹고 싶어 해");
        // -고 있다 is no optional join, and typed spaces stay.
        assert_eq!(join("먹고 있다"), "먹고 있다");
        // The choice belongs to auxiliaries alone; a later line replaces it.
        assert_eq!(Rules::parse("compound\tjoin_all"), Rules::default());
        assert_eq!(apply("auxiliaries\tjoin_all\nauxiliaries\tjoin", "확인해%주세요"), "확인해 주세요");
    }

    #[test]
    fn long_compound_verbs_stay_apart_from_an_auxiliary() {
        let join = |s| apply("auxiliaries\tjoin", s);
        assert_eq!(join("물에 떠내려가^버렸다"), "물에 떠내려가 버렸다");
        assert_eq!(join("쓰러질^만하다 쓰러지는^듯하다"), "쓰러질 만하다 쓰러지는 듯하다");
        assert_eq!(join("집에 가^버렸다 기다려^봤다"), "집에 가버렸다 기다려봤다");
        assert_eq!(join("적어^둘^만하다"), "적어둘 만하다");
        // The dictionary word has to lie inside the word itself.
        assert_eq!(join("밑으로 내려 가^봤다"), "밑으로 내려 가봤다");
    }

    #[test]
    fn one_word_verbs_are_not_split() {
        // '^' marks the auxiliary; the tagger calls it a verb.
        let spaced = |s| {
            let (t, mut gaps) = read(s);
            gaps.iter_mut().filter(|g| g.auxiliary > 0.5).for_each(|g| g.tag = 10);
            let words = |w: &str| if ["물어보", "물어봐", "도와드리", "지나가"].contains(&w) { class::WHOLE_VERB } else { 0 };
            let cut = Rules::default().decide(&t, &vec![false; t.len()], &gaps, words);
            t.iter().zip(cut).flat_map(|(&c, s)| s.then_some(' ').into_iter().chain([c])).collect::<String>()
        };
        assert_eq!(spaced("안 물어^봤는데 도와^드릴까요 먹어^봤다"), "안 물어봤는데 도와드릴까요 먹어 봤다");
        assert_eq!(spaced("여름이 지나 가을이 왔다"), "여름이 지나 가을이 왔다");
    }

    #[test]
    fn grammar_settles_what_people_write_both_ways() {
        let same = |s: &str| assert_eq!(apply("", s), s.replace('^', ""));
        // -ㄹ게 and -ㄹ걸 at the end of a clause, against the bound noun 것.
        assert_eq!(apply("", "내가 할 게"), "내가 할게");
        assert_eq!(apply("", "이따 갈 게요 할 게ㅋㅋ 놓을 게."), "이따 갈게요 할게ㅋㅋ 놓을게.");
        same("먹을 게 없어");
        same("할 게 많아");
        assert_eq!(apply("", "가 ㄴ 네 ㅔ 이거 ㄹㅇ 맞아"), "가ㄴ 네ㅔ 이거 ㄹㅇ 맞아");
        assert_eq!(apply("", "3년전에 5분뒤 2시간후에도"), "3년 전에 5분 뒤 2시간 후에도");
        same("3일전국 완전 2일후반 오전");
        // Weeks, months and episodes.
        assert_eq!(apply("", "이번주 금요일 지난 주에 다음화는 그 다음에"), "이번 주 금요일 지난주에 다음 화는 그다음에");
        same("이번 주제 다음 화면 이번주말");
        // Possession.
        assert_eq!(apply("", "제거예요 니거야 이거 내거 우리거는 제건데요"), "제 거예요 니 거야 이거 내 거 우리 거는 제 건데요");
        same("제거했다 제거 네거리 내거나 네거티브 내건 조건 누구");
    }

    #[test]
    fn phrases_with_one_right_spacing() {
        let same = |s: &str| assert_eq!(apply("", s), s.replace('^', ""));
        assert_eq!(apply("", "되긴해 예쁘긴한데"), "되긴 해 예쁘긴 한데");
        same("요긴하게 썼다");
        assert_eq!(apply("", "내일같이 보자 새벽같이"), "내일 같이 보자 새벽같이");
        assert_eq!(apply("", "니 뭐하노 뭐해 좀 뭐하다"), "니 뭐 하노 뭐 해 좀 뭐하다");
        assert_eq!(apply("", "듣다보니 하다보면 쳐다보니"), "듣다 보니 하다 보면 쳐다보니");
        assert_eq!(apply("", "아무 생각없이"), "아무 생각 없이");
        assert_eq!(apply("", "일이 잘 돼 간다"), "일이 잘돼 간다");
        assert_eq!(apply("", "하루종일 잤다 다음날 마지막날에"), "하루 종일 잤다 다음 날 마지막 날에");
        // One try, or a count.
        assert_eq!(apply("", "한 번 먹어^봐"), "한번 먹어 봐");
        assert_eq!(apply("", "밥 한 번 먹자"), "밥 한번 먹자");
        assert_eq!(apply("", "다시 한 번 설명했다"), "다시 한번 설명했다");
        same("한 번 봤다");
        same("하루에 한 번 먹자");
        same("딱 한 번 보자");
        same("한 번 더 보자");
        same("다시 한 번만 말해");
    }

    #[test]
    fn listed_new_words_are_not_split() {
        assert_eq!(apply("", "진짜 킹 받네 완전 답정 너야"), "진짜 킹받네 완전 답정너야");
        assert_eq!(apply("", "일반 인터넷 일반 인 두 명"), "일반 인터넷 일반인 두 명");
        assert_eq!(apply("", "일반 인이라도 일반 인임"), "일반인이라도 일반인임");
        assert_eq!(apply("", "솔까 말난 반대야 솔까 말은"), "솔까말 난 반대야 솔까말은");
    }

    #[test]
    fn only_dictionary_nouns_are_joined() {
        assert_eq!(apply("compound\tjoin", "교육~기관은 학교~도서관~이용~시간에"), "교육기관은 학교 도서관 이용 시간에");
        assert_eq!(apply("compound\tjoin", "봄~비가 온다"), "봄비가 온다");
        assert_eq!(apply("", "봄~비가 온다"), "봄 비가 온다");
    }

    #[test]
    fn numbers_and_units() {
        assert_eq!(apply("number_units\tseparate", "사과 10#개를"), "사과 10 개를");
        assert_eq!(apply("number_units\tjoin\ndate_units\tseparate", "2026#년 10#개"), "2026 년 10개");
        assert_eq!(apply("time_units\tseparate", "3#시간 3#시에"), "3시간 3 시에");
        assert_eq!(apply("", "이십일만오천삼백"), "이십일만 오천삼백");
    }

    #[test]
    fn user_words_and_remembered_boundaries_win() {
        assert_eq!(apply("word\t갓생러", "저는 갓 생러입니다"), "저는 갓생러입니다");
        assert_eq!(apply("word\t사과", "회사 과장이 왔다"), "회사 과장이 왔다");
        assert_eq!(apply("word\t나무", "나 무엇을"), "나 무엇을");
        assert_eq!(apply("auxiliaries\tjoin\nlearned\t먹어버렸다\t먹어 버렸다", "다 먹어^버렸다"), "다 먹어 버렸다");
        assert_eq!(apply("word\tC++\nword\t가\nword\t사 과\nnonsense", "사 과"), "사 과");
    }

    #[test]
    fn terms_and_short_words() {
        assert_eq!(apply("technical\tjoin", "교양 교육을 받다"), "교양교육을 받다");
        assert_eq!(apply("term\tcustom\tjoin\t새 나라\t새나라", "새 나라의 어린이"), "새나라의 어린이");
        assert_eq!(apply("short_words\tjoin", "좀 더 큰 차"), "좀더 큰 차");
    }

    #[test]
    fn typed_spaces_stay_and_symbols_are_left_alone() {
        let (t, gaps) = read("학교에");
        assert_eq!(Rules::default().decide(&t, &[false, true, false], &gaps, |_| 0), [false, true, false]);
        assert_eq!(apply("", "웃겨 ㅋㅋ A 4 가 (나 가 · 나"), "웃겨ㅋㅋ A4 가 (나 가·나");
    }

    #[test]
    fn particles() {
        for s in ["", "은", "에서부터", "에서만은", "까지도", "만", "도", "으로부터"] {
            assert!(is_particle(s), "{s}");
        }
        for s in ["입니다", "차", "은은", "가방"] {
            assert!(!is_particle(s), "{s}");
        }
    }
}
