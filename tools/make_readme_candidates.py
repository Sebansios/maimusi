#!/usr/bin/env python3
"""Draw the candidate window demo of the README as a GIF on macOS, with the app's own window view."""
import json
from pathlib import Path
import subprocess
import tempfile

from make_readme_demo import ROOT, typing

TEXT = "유기체가 지구에 처음 나타난 때부터"
TARGET = 1  # 후보를 고를 어절
# 0.6.0에서 TEXT를 치고 Space, ← 세 번, ↓를 눌렀을 때 나온 후보와 설명(기본 설정).
CANDIDATES = [
    ("지구에", ""), ("地球에", "땅 지, 옥경쇠 구"), ("🌍에", "이모지"), ("地區에", "땅 지, 감출 구"),
    ("知舊에", "알 지, 옛 구"), ("持久에", "가질 지, 오랠 구"), ("遲久에", "늦을 지, 오랠 구"), ("地久에", "땅 지, 오랠 구"),
    ("指球에", "손가락 지, 옥경쇠 구"), ("🌎에", "이모지"), ("🌏에", "이모지"), ("🌐에", "이모지"), ("地溝에", "땅 지, 개천 구 · 벽자"),
    ("jigue", "로마자 표기법"), ("chigue", "매큔–라이샤워"), ("cikwuey", "예일"),
]

def steps():
    words = TEXT.split(" ")
    def step(hold, word=TARGET, candidate=0, window=True):
        shown = words.copy(); shown[TARGET] = CANDIDATES[candidate][0]
        return {"words": shown, "word": word, "selected": candidate if window and candidate else None, "hold": hold}
    yield step(0.5, word=len(words) - 1)                                       # Space: 마지막 어절을 고른 상태
    for i in range(len(words) - 2, TARGET, -1): yield step(0.18, word=i)       # ←
    yield step(0.5)
    yield step(1.1, candidate=1)                                               # ↓
    yield step(1.6, candidate=2)                                               # ↓
    yield step(2.2, word=-1, candidate=2, window=False)                        # Enter

def main():
    destination = ROOT / "docs/assets/readme-candidates.gif"
    with tempfile.TemporaryDirectory(prefix="maimusi-demo-") as tmp:
        binary, data = Path(tmp) / "render", Path(tmp) / "demo.json"
        items, notes = zip(*CANDIDATES)
        data.write_text(json.dumps({"frames": typing(TEXT), "steps": list(steps()), "items": items, "notes": notes}, ensure_ascii=False))
        sources = [ROOT / "macos/tools/readme_candidates.swift", ROOT / "macos/Sources/CandidateView.swift", ROOT / "macos/Sources/CandidateTheme.swift"]
        subprocess.run(["swiftc", "-swift-version", "5", "-import-objc-header", str(ROOT / "core/include/hangul_core.h"),
                        *map(str, sources), "-o", str(binary)], check=True)
        subprocess.run([str(binary), str(destination), str(data)], check=True)
    print(f"{destination} ({destination.stat().st_size} bytes)")

if __name__ == "__main__": main()
