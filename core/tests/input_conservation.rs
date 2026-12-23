//! No key sequence may lose, duplicate or split what was typed.
use hangul_core::composer::Composer;
use hangul_core::layout::Layout;
use hangul_core::{Backend, Key, Options, Session, SpaceInConversion};

/// Puts a space after every third character, so conversions have several words.
struct Thirds;
impl Backend for Thirds {
    fn space(&mut self, text: &str) -> Option<String> {
        let mut out = String::new();
        for (i, c) in text.chars().filter(|c| *c != ' ').enumerate() {
            if i > 0 && i % 3 == 0 {
                out.push(' ');
            }
            out.push(c);
        }
        Some(out)
    }
    fn candidates(&mut self, _word: &str) -> Vec<(String, String)> {
        Vec::new()
    }
}

/// What a plain two-set keyboard would have produced, ignoring spaces.
#[derive(Default)]
struct Plain {
    text: String,
    composer: Composer,
}
impl Plain {
    fn key(&mut self, ch: char) {
        match Layout::Dubeolsik.map(ch) {
            Some(jamo) => self.text.extend(self.composer.feed(jamo)),
            None => {
                self.end();
                self.text.push(ch);
            }
        }
    }
    fn end(&mut self) {
        self.text.extend(self.composer.flush());
    }
    fn shown(&self) -> String {
        self.text.chars().chain(self.composer.preedit()).collect()
    }
}

#[test]
fn every_typed_character_survives_any_key_sequence() {
    const TYPED: &[char] = &['r', 'k', 's', 'E', 'k', 'f', 'r', 'h', 'k', 'd', 'l', '3', '.', '@', 'Q', 'T'];
    let mut state = 0x2026_1224_u64;
    let mut next = |n: usize| {
        state = state.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        (state >> 33) as usize % n
    };
    for round in 0..600 {
        let mut session = Session::new(Options {
            max_buffer: [4, 9, 1000][round % 3],
            convert_on_space: round % 5 != 0,
            enter_passes_through: round % 2 == 0,
            // Cycling would replace words with their romanization.
            space_in_conversion: SpaceInConversion::Commit,
            ..Options::default()
        });
        let (mut plain, mut committed) = (Plain::default(), String::new());
        for _ in 0..120 {
            let out = if next(4) > 0 {
                let ch = TYPED[next(TYPED.len())];
                plain.key(ch);
                session.handle(Key::Char(ch), &mut Thirds)
            } else {
                plain.end();
                let keys = [Key::Space, Key::ShiftSpace, Key::Enter, Key::Tab, Key::Left, Key::Right,
                    Key::ShrinkSegment, Key::ExpandSegment, Key::MergePrevious, Key::MergeNext, Key::Other];
                match next(keys.len() + 1) {
                    i if i < keys.len() => session.handle(keys[i], &mut Thirds),
                    _ => session.commit_all(&mut Thirds),
                }
            };
            committed.push_str(&out.commit);
            let shown: String = committed.chars().chain(out.preedit.chars()).filter(|c| *c != ' ').collect();
            assert_eq!(shown, plain.shown(), "round {round}");
        }
    }
}
