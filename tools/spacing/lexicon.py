"""사전 + 말뭉치에서 찾은 새말 + 위키백과 표제어 + 직접 적은 목록 -> lexicon.json"""

import json, gzip, re, os

from common import *

os.chdir(f"{WORK}/data")
lex = json.load(open("lex_dict.json"))
mined = json.load(open("mined.json"))
freq = json.load(open("titlefreq.json"))
ok = re.compile(r"[가-힣A-Za-z0-9]{2,12}")
for w in mined["new"]:
    lex[w] = lex.get(w, 0) | C["new"]
for w in mined["comp"]:
    lex[w] = lex.get(w, 0) | C["comp"]
spaced = set()
one = set()
for f in ("kowiki_titles.gz", "kowikt_titles.gz"):
    for l in gzip.open(f, "rt", encoding="utf-8"):
        t = re.sub(r"_\(.*?\)$", "", l.strip())
        if "_" in t:
            spaced.add(t.replace("_", "").lower())
        elif ok.fullmatch(t) and re.search("[가-힣]", t):
            one.add(t)
k = 0
for t in one:
    if t in lex or freq.get(t.lower(), 0) < 3:
        continue
    lex[t] = C["comp"] if t.lower() in spaced else C["proper"]
    k += 1
low = {}
for w, v in lex.items():
    low[w.lower()] = low.get(w.lower(), 0) | v
json.dump(low, open("lexicon_noauthored.json", "w"), ensure_ascii=False)
n = 0
for w, c, _ in new_words():
    n += w not in low
    v = low.get(w, 0)
    low[w] = (v & ~C["comp"] if c == C["new"] else v) | c
json.dump(low, open("lexicon.json", "w"), ensure_ascii=False)
print("위키", k, "직접 새로", n, "모두", len(low), {c: sum(1 for v in low.values() if v & b) for c, b in C.items()})
