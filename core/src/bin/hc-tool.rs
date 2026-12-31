//! Developer tool for the spacing engine.
//!
//! hc-tool space <model.hctg> [rules.txt]     spaced lines from stdin
//! hc-tool gaps  <model.hctg>                 what the tagger says about every gap
//! hc-tool check <model.hctg> <check.tsv>     compare with the training program
//! hc-tool rules <model.hctg> [rules.txt]     spaced lines from what another tagger says, in the form of `gaps`

use hangul_core::spacing::tagger::Gap;
use hangul_core::spacing::{Engine, Rules, Tagger};
use std::io::{BufRead, Write};
use std::path::Path;

/// The letters of a line and whether a space was typed before each.
fn letters(line: &str) -> (Vec<char>, Vec<bool>) {
    let (mut letters, mut typed, mut space) = (Vec::new(), Vec::new(), false);
    for c in line.chars() {
        if c != ' ' {
            letters.push(c);
            typed.push(space);
        }
        space = c == ' ';
    }
    (letters, typed)
}

/// Every number the training program wrote for a few sentences must come out
/// of this library too (text, space, two auxiliary kinds, compound, unit, tag).
fn check(tagger: &Tagger, expected: &str) {
    let mut worst = 0f32;
    for line in std::fs::read_to_string(expected).expect("read expected values").lines() {
        let fields: Vec<&str> = line.split('\t').collect();
        let (letters, typed) = letters(fields[0]);
        let gaps = tagger.read(&letters, &typed, &Default::default());
        let numbers = |i: usize| fields[i].split(' ').map(|x| x.parse::<f32>().unwrap()).collect::<Vec<_>>();
        let get: [fn(&Gap) -> f32; 5] =
            [|g| g.space, |g| g.auxiliary, |g| g.strict_auxiliary, |g| g.compound, |g| g.unit];
        for (i, get) in get.iter().enumerate() {
            let want = numbers(i + 1);
            assert_eq!(want.len(), gaps.len());
            worst = want.iter().zip(&gaps).fold(worst, |w, (a, b)| w.max((a - get(b)).abs()));
        }
        assert!(numbers(6).iter().zip(&gaps).all(|(a, b)| *a as u8 == b.tag), "tags differ: {}", fields[0]);
    }
    println!("largest difference {worst:.5}");
    assert!(worst < 0.01, "the runtime disagrees with the training program");
}

/// Apply the rules to the numbers of a tagger that is still being trained.
/// Only the word list of `tagger` is used.
fn apply_rules(tagger: &Tagger, rules: &Rules, lines: impl Iterator<Item = String>, mut out: impl Write) {
    let (mut letters, mut gaps) = (Vec::new(), Vec::new());
    for line in lines {
        let fields: Vec<&str> = line.split('\t').collect();
        if let [c, space, auxiliary, strict, compound, unit, tag] = fields[..] {
            let number = |x: &str| x.parse::<f32>().expect("a number");
            letters.push(c.chars().next().expect("a letter"));
            gaps.push(Gap {
                space: number(space),
                auxiliary: number(auxiliary),
                strict_auxiliary: number(strict),
                compound: number(compound),
                unit: number(unit),
                tag: tag.parse().expect("a tag"),
            });
            continue;
        }
        let cut = rules.decide(&letters, &vec![false; letters.len()], &gaps, |w| tagger.classes_of(w));
        let spaced: String = letters.iter().zip(cut).flat_map(|(&c, s)| s.then_some(' ').into_iter().chain([c])).collect();
        writeln!(out, "{spaced}").unwrap();
        letters.clear();
        gaps.clear();
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let command = args.get(1).map(String::as_str).unwrap_or_default();
    if args.len() < 3 || !["space", "gaps", "check", "rules"].contains(&command) || command == "check" && args.len() < 4 {
        eprintln!("usage: hc-tool space|gaps|check|rules <model.hctg> [rules.txt | check.tsv]");
        std::process::exit(2);
    }
    let tagger = Tagger::load(Path::new(&args[2])).unwrap_or_else(|e| {
        eprintln!("{e}");
        std::process::exit(1)
    });
    if command == "check" {
        return check(&tagger, &args[3]);
    }
    let mut out = std::io::stdout().lock();
    let lines = std::io::stdin().lock().lines().map(|l| l.expect("UTF-8 input"));
    if command == "gaps" {
        for line in lines {
            let (letters, typed) = letters(&line);
            for (c, g) in letters.iter().zip(tagger.read(&letters, &typed, &Default::default())) {
                writeln!(out, "{c}\t{:.2}\t{:.2}\t{:.2}\t{:.2}\t{:.2}\t{}", g.space, g.auxiliary, g.strict_auxiliary, g.compound, g.unit, g.tag).unwrap();
            }
            writeln!(out).unwrap();
        }
        return;
    }
    let rules = args.get(3).map(|path| Rules::parse(&std::fs::read_to_string(path).expect("read rules"))).unwrap_or_default();
    if command == "rules" {
        return apply_rules(&tagger, &rules, lines, out);
    }
    let mut engine = Engine::new(tagger);
    engine.configure(rules);
    for line in lines {
        writeln!(out, "{}", engine.space(&line)).unwrap();
    }
}
