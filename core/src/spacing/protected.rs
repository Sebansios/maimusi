//! Addresses, numbers, paths and identifiers whose inside is never respaced.
//! Korean written right against one (수치3.14를확인했다) is prose again.

fn word(c: char) -> bool {
    c.is_alphanumeric() || c == '_'
}

fn ascii_word(c: char) -> bool {
    c.is_ascii_alphanumeric() || c == '_'
}

fn opaque(c: char) -> bool {
    !c.is_whitespace() && !"<>\"「」『』".contains(c)
}

fn run(t: &[char], from: usize, f: impl Fn(char) -> bool) -> usize {
    t[from.min(t.len())..].iter().take_while(|&&c| f(c)).count() + from
}

fn starts(t: &[char], at: usize, s: &str) -> bool {
    s.chars().enumerate().all(|(i, c)| t.get(at + i) == Some(&c))
}

/// Characters after a prefix that ends at `from`; `None` when there are none.
fn rest(t: &[char], from: usize) -> Option<usize> {
    let end = run(t, from, opaque);
    (end > from).then_some(end)
}

fn address(t: &[char], i: usize) -> Option<usize> {
    if starts(t, i, "www.") {
        return rest(t, i + 4);
    }
    if !t[i].is_ascii_alphabetic() {
        return None;
    }
    let scheme = run(t, i + 1, |c| c.is_ascii_alphanumeric() || "+.-".contains(c));
    if starts(t, scheme, "://") {
        return rest(t, scheme + 3);
    }
    if starts(t, i + 1, ":\\") {
        return rest(t, i + 3);
    }
    None
}

fn rooted_path(t: &[char], i: usize) -> Option<usize> {
    if i > 0 && word(t[i - 1]) {
        return None;
    }
    let prefix = ["~/", "/", "../", "./", "\\\\"].iter().find(|p| starts(t, i, p))?;
    rest(t, i + prefix.chars().count())
}

fn email(t: &[char], i: usize) -> Option<usize> {
    let at = run(t, i, |c| word(c) || ".+-".contains(c));
    if at == i || t.get(at) != Some(&'@') {
        return None;
    }
    let end = run(t, at + 1, |c| word(c) || ".-".contains(c));
    (at + 2..end).rev().find_map(|dot| {
        let tail = run(t, dot + 1, |c| c.is_ascii_alphabetic());
        (t[dot] == '.' && tail >= dot + 3).then_some(tail)
    })
}

fn number(t: &[char], i: usize) -> Option<usize> {
    if i > 0 && ascii_word(t[i - 1]) {
        return None;
    }
    let digits = |from: usize| run(t, from, |c| c.is_ascii_digit());
    let signed = "+-".contains(t[i]);
    let start = i + signed as usize;
    let mut end = digits(start);
    if end == start {
        // .5, but not the end of a sentence: 끝났다.3월에.
        if t.get(start) != Some(&'.') || digits(start + 1) == start + 1 || i > 0 && word(t[i - 1]) {
            return None;
        }
        end = digits(start + 1);
    } else {
        let mut parts = 0;
        while t.get(end).is_some_and(|c| ".,:/-".contains(*c)) && digits(end + 1) > end + 1 {
            end = digits(end + 1);
            parts += 1;
        }
        if parts == 0 && !signed {
            return None;
        }
    }
    if t.get(end).is_some_and(|c| "eE".contains(*c)) {
        let from = end + 1 + t.get(end + 1).is_some_and(|c| "+-".contains(*c)) as usize;
        if digits(from) > from {
            end = digits(from);
        }
    }
    Some(end)
}

/// The first name, version or path in the words that start at `i`.
fn identifier(t: &[char], i: usize) -> Option<(usize, usize)> {
    let mut end = run(t, i, word);
    if end == i {
        return None;
    }
    while t.get(end).is_some_and(|c| "-./:\\".contains(*c)) && t.get(end + 1).is_some_and(|&c| word(c)) {
        end = run(t, end + 1, word);
    }
    let korean = |k: usize| !ascii_word(t[k]);
    let path = t[i..end].iter().any(|c| "._\\".contains(*c));
    // Next to Korean these are mostly punctuation: 갔다.그리고, 1.사과, 끝났다.3월, 준비물:우산, 남/녀.
    let mark = |k: usize| {
        k > i && k + 1 < end
            && match t[k] {
                '_' | '\\' => true,
                '/' => path || !korean(k - 1) && !korean(k + 1),
                '.' => !korean(k + 1) && (!korean(k - 1) || t[k + 1].is_ascii_alphabetic()),
                '-' | ':' => !korean(k - 1) && !korean(k + 1),
                _ => false,
            }
    };
    let first = (i..end).find(|&k| mark(k))?;
    let start = if korean(first - 1) { i } else { (i..first).rev().take_while(|&k| !korean(k)).last().unwrap_or(first) };
    let mut stop = first;
    while mark(stop) {
        if korean(stop + 1) {
            return Some((start, end));
        }
        stop = run(t, stop + 1, |c| c.is_ascii_alphanumeric());
    }
    Some((start, stop))
}

/// Ranges of `t` that must stay exactly as typed, in order.
pub fn protected_ranges(t: &[char]) -> Vec<(usize, usize)> {
    let (mut found, mut i) = (Vec::new(), 0);
    while i < t.len() {
        if t[i].is_whitespace() {
            i += 1;
        } else if let Some(end) = address(t, i).or_else(|| rooted_path(t, i)).or_else(|| email(t, i)).or_else(|| number(t, i)) {
            found.push((i, end));
            i = end;
        } else if let Some((start, end)) = identifier(t, i) {
            found.push((start, end));
            i = end;
        } else {
            i += 1;
        }
    }
    found
}

#[cfg(test)]
mod tests {
    use super::*;

    fn whole(s: &str) -> bool {
        let t: Vec<char> = s.chars().collect();
        protected_ranges(&t) == [(0, t.len())]
    }

    #[test]
    fn identifiers_are_opaque() {
        for s in [
            "example.com", "api.example.co.kr", "localhost:8080", "192.168.0.1", "v1.2.3", "AB-123", "foo_bar",
            "namespace:value", "보고서.pdf", "서울.일정.md", "보고서.PDF", "자료.customext42",
            "자료_백업",
            "문서/최종.백업", "문서\\보고서.pdf", "/tmp/서울.일정.md", "./서울.일정.md", "../문서/보고서.hwp",
            "~/문서/초안.백업", r"C:\Users\public\보고서.pdf", r"\\server\share\서울.일정.md", "name@example.org",
            "이름@예시.com", "a+b@example.com", "https://example.org/한국어/자료?x=3.14&y=2026-09-21#part",
            "https://예시.한국/자료", "www.example.org/자료", "ftp://example.org/f.txt", "-12.50", "+3.14", ".5", "-.5",
            "1,234.56", "2026-09-21", "2026/09/21", "12:34:56",
        ] {
            assert!(whole(s), "{s}");
        }
    }

    #[test]
    fn korean_against_one_is_prose() {
        for (s, inside) in [
            ("오늘foo_bar값을봤어", "foo_bar"), ("보고서.pdf를읽었다", "보고서.pdf"), ("수치3.14를확인했다", "3.14"),
            ("버전v1.2.3을썼다", "v1.2.3"), ("example.com주소를썼다", "example.com"), ("전화는010-1234-5678이야", "010-1234-5678"),
            ("오전10:30에만나", "10:30"), ("TCP/IP를쓴다", "TCP/IP"), ("가격은3.5만원.다섯개샀다", "3.5"), ("3.14와2.72", "3.14 2.72"),
        ] {
            let t: Vec<char> = s.chars().collect();
            let got: Vec<String> = protected_ranges(&t).iter().map(|&(a, b)| t[a..b].iter().collect()).collect();
            assert_eq!(got.join(" "), inside, "{s}");
        }
    }

    #[test]
    fn prose_is_not() {
        for s in ["준비물:우산", "1.사과2.배", "끝났다.3월에", "남/녀", "서울-부산", "오늘학교에갔다.친구를만났다", "제1장은끝났다.제2장을읽었다", "API를썼다.결과가나왔다", "3개를", "ㅋㅋ", "_"] {
            assert!(protected_ranges(&s.chars().collect::<Vec<_>>()).is_empty(), "{s}");
        }
        let t: Vec<char> = "왔다.다시봤다 보고서.pdf와는 https://example.org/자료 3.14 끝났다.집에".chars().collect();
        let got: Vec<String> = protected_ranges(&t).iter().map(|&(a, b)| t[a..b].iter().collect()).collect();
        assert_eq!(got, ["보고서.pdf", "https://example.org/자료", "3.14"]);
    }
}
