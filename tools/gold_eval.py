#!/usr/bin/env python3
"""직접 쓴 시험지(engine/tests/gold)로 띄어쓰기를 채점한다.

표시의 뜻은 engine/tests/gold/README.md. 공백을 모두 지운 입력을 복원하게 한다.

    cargo build --release --manifest-path core/Cargo.toml
    python tools/gold_eval.py build/models/spacing.hctg [--show]

--show는 dev에서 틀린 문장만 보여 준다. test의 문장은 보지 않는다.
"""
from collections import defaultdict
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "engine" / "tests" / "gold"
SETTINGS = {"기본 설정": "", "붙이기 설정": "auxiliaries\tjoin\ncompound\tjoin\n"}
MARKS = " ^%~|"


def load(name):
    rows = []
    for line in (GOLD / f"{name}.tsv").read_text(encoding="utf-8").splitlines():
        category, text = line.split("\t")
        raw, marks = [], {}
        for char in text:
            if char in MARKS:
                marks[len(raw)] = char
            else:
                raw.append(char)
        rows.append((category, "".join(raw), marks))
    return rows


def cuts(text):
    result, position = set(), 0
    for char in text:
        if char == " ":
            result.add(position)
        else:
            position += 1
    return result


def score(rows, space, auxiliaries="separate", show=False):
    """space(raw) -> text. 자리마다 채점하고, 옵션 자리는 따로 센다."""
    stat = defaultdict(lambda: dict(n=0, exact=0, tp=0, fp=0, fn=0, option=0, option_ok=0))
    for category, raw, marks in rows:
        out = space(raw)
        assert out.replace(" ", "") == raw, (raw, out)
        got, wrong, bucket = cuts(out), [], stat[category]
        for i in range(1, len(raw)):
            mark = marks.get(i, "")
            # 말끝의 ㅋㅋ·ㅠㅠ는 띄기도 하고 붙이기도 한다. 채점하지 않는다.
            if mark in ("~", "|") or raw[i] in "ㅋㅎㅠㅜㄷ" and raw[i - 1] not in "ㅋㅎㅠㅜㄷ":
                continue
            want = mark in (" ", "%") or mark == "^" and auxiliaries == "separate"
            if mark in ("^", "%"):
                bucket["option"] += 1
                bucket["option_ok"] += (i in got) == want
            else:
                bucket["tp"] += want and i in got
                bucket["fp"] += not want and i in got
                bucket["fn"] += want and i not in got
            if (i in got) != want:
                wrong.append(i)
        bucket["n"] += 1
        bucket["exact"] += not wrong
        if show and wrong:
            gold = "".join((marks.get(i, "") if i else "") + c for i, c in enumerate(raw))
            print(f"  [{category}] {out}   ← {gold}")
    return stat


def table(stat):
    lines, total = [], defaultdict(int)
    for category, b in stat.items():
        for key, value in b.items():
            total[key] += value
    for category, b in [*stat.items(), ("합계", total)]:
        f1 = 200 * b["tp"] / max(1, 2 * b["tp"] + b["fp"] + b["fn"])
        option = f"{b['option_ok']}/{b['option']}" if b["option"] else "-"
        lines.append(f"{category:5s} 문장 {b['exact']:3d}/{b['n']:3d} ({100 * b['exact'] / b['n']:5.1f}%)  "
                     f"F1 {f1:5.1f}  더 띔 {b['fp']:3d}  덜 띔 {b['fn']:3d}  옵션 {option}")
    return "\n".join(lines)


def spaced(model, rules, lines):
    """입력기에 들어가는 실행부로 띄어 쓴다."""
    tool = ROOT / "core/target/release" / ("hc-tool.exe" if sys.platform == "win32" else "hc-tool")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "rules.txt"
        path.write_text(rules, encoding="utf-8")
        run = subprocess.run([tool, "space", model, path], input="\n".join(lines) + "\n",
                             capture_output=True, encoding="utf-8", check=True)
    return dict(zip(lines, run.stdout.splitlines(), strict=True))


def main():
    model, show = sys.argv[1], "--show" in sys.argv
    for setting, rules in SETTINGS.items():
        auxiliaries = "join" if rules else "separate"
        for name in ("test", "noisy_test", "test2", "noisy_test2", "dev", "noisy_dev", "dev2", "noisy_dev2"):
            rows = load(name)
            out = spaced(model, rules, [raw for _, raw, _ in rows])
            print(f"## {setting} {name}")
            print(table(score(rows, out.get, auxiliaries, show and "dev" in name)))


if __name__ == "__main__":
    main()
