#!/usr/bin/env python3
"""Recreate the official website's illustrative Hangul demo as a GIF on macOS."""
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
# A fixed, non-personal example; the animation follows the official page.
TEXT = "나는 학교에 간다."
CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"
VOWELS = {"ㅗㅏ":"ㅘ", "ㅗㅐ":"ㅙ", "ㅗㅣ":"ㅚ", "ㅜㅓ":"ㅝ", "ㅜㅔ":"ㅞ", "ㅜㅣ":"ㅟ", "ㅡㅣ":"ㅢ"}
FINALS = {"ㄱㅅ":"ㄳ", "ㄴㅈ":"ㄵ", "ㄴㅎ":"ㄶ", "ㄹㄱ":"ㄺ", "ㄹㅁ":"ㄻ", "ㄹㅂ":"ㄼ", "ㄹㅅ":"ㄽ", "ㄹㅌ":"ㄾ", "ㄹㅍ":"ㄿ", "ㄹㅎ":"ㅀ", "ㅂㅅ":"ㅄ"}
def unpair(table, char):
    return next((key for key, value in table.items() if value == char), char)

def typing(text):
    keys = []
    for ch in text.replace(" ", ""):
        c = ord(ch) - 0xac00
        if not 0 <= c <= 11171:
            keys.append(ch); continue
        keys.extend(CHO[c // 588] + unpair(VOWELS, JUNG[c % 588 // 28]))
        if c % 28: keys.extend(unpair(FINALS, JONG[c % 28]))
    done, cur, frames = "", {}, []
    def compose():
        if cur.get("cho") and cur.get("jung"):
            return chr(0xac00 + (CHO.index(cur["cho"]) * 21 + JUNG.index(cur["jung"])) * 28 + JONG.index(cur.get("jong", " ")))
        return cur.get("cho", cur.get("jung", ""))
    for key in keys:
        if key in JUNG:
            if not cur: cur = {"jung":key}
            elif not cur.get("jung"): cur["jung"] = key
            elif cur.get("jong"):
                parts = unpair(FINALS, cur["jong"])
                nxt = parts[-1]; cur["jong"] = parts[0] if len(parts) == 2 else " "
                done += compose(); cur = {"cho":nxt, "jung":key}
            elif cur.get("cho") and cur["jung"] + key in VOWELS: cur["jung"] = VOWELS[cur["jung"] + key]
            else: done += compose(); cur = {"jung":key}
        elif key in CHO:
            if not cur or not cur.get("cho") or not cur.get("jung"):
                done += compose(); cur = {"cho":key}
            elif not cur.get("jong") and key in JONG: cur["jong"] = key
            elif cur.get("jong") and cur["jong"] + key in FINALS: cur["jong"] = FINALS[cur["jong"] + key]
            else: done += compose(); cur = {"cho":key}
        else: done += compose() + key; cur = {}
        composing = compose()
        try: (done[-1:] + composing).encode("euc-kr")
        except UnicodeEncodeError: continue
        frames.append([done, composing])
    frames.append([done + compose(), ""])
    return frames

def main():
    destination = ROOT / "docs/assets/readme-demo.gif"
    with tempfile.TemporaryDirectory(prefix="maimusi-demo-") as tmp:
        binary, data = Path(tmp) / "render", Path(tmp) / "frames.json"
        data.write_text(json.dumps({"text":TEXT, "frames":typing(TEXT)}, ensure_ascii=False))
        subprocess.run(["swiftc", str(ROOT / "macos/tools/readme_demo.swift"), "-o", str(binary)], check=True)
        subprocess.run([str(binary), str(destination), str(data)], check=True)
    print(f"{destination} ({destination.stat().st_size} bytes)")

if __name__ == "__main__": main()
