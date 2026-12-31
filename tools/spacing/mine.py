"""사전에 없는 말(외래어·신조어·이름)을 말뭉치에서 찾는다. 조사·어미가 여러 가지로 붙고, 띄어 쓴 꼴보다 붙여 쓴 꼴이 많은 줄기만 남긴다."""

import sys, os, glob, json, re, multiprocessing as mp
from collections import Counter, defaultdict

from common import *

os.chdir(f"{WORK}/data")
INV = np.empty(VOCAB + 1, dtype="U1")
INV[:] = "\x01"
for i in range(11172):
    INV[i + 1] = chr(0xAC00 + i)
for i in range(51):
    INV[JAMO0 + i] = chr(0x3131 + i)
for i in range(26):
    INV[LAT0 + i] = chr(97 + i)
SUF = "은 는 이 가 을 를 에 에서 의 도 만 로 으로 와 과 랑 이랑 하고 한테 에게 부터 까지 보다 처럼 같은 마다 이나 이라 이라서 이다 이고 이네 이네요 이야 이지 이죠 입니다 이에요 예요 이라고 라고 이라는 라는 이란 들 들은 들이 들을 들의 에는 에도 에서는 으로는 로는 이며 인데 이었다 였다 인 님 해 하는 한 할 했 하면 하지 하게 합니다 해서 했는데 했다 하기 했어요 하다 하세요 하자 되는 된 되고 됐다 된다".split()
SUF = sorted(set(SUF), key=len, reverse=True)
SS = set(SUF)
W = re.compile(r"[가-힣a-z]{2,16}")
JX = [
    "은",
    "는",
    "이",
    "가",
    "을",
    "를",
    "에",
    "의",
    "도",
    "만",
    "로",
    "와",
    "과",
    "랑",
    "들",
    "에서",
    "으로",
    "하고",
    "까지",
    "부터",
    "한",
    "할",
    "해",
    "하는",
    "된",
    "인",
    "님",
    "고",
    "다",
    "면",
    "지",
    "게",
    "서",
    "요",
    "네",
    "데",
    "며",
    "던",
    "자",
    "니",
    "나",
]


def eoj(f):
    z = np.load(f)
    ids = z["ids"]
    y = z["y"]
    n = z["n"]
    ch = INV[ids]
    st = np.zeros(len(ids), bool)
    st[np.concatenate([[0], np.cumsum(n)[:-1]]).astype(int)] = True
    cut = np.flatnonzero(st | ((y & 1) > 0))
    s = "".join(ch.tolist())
    e = np.append(cut[1:], len(ids))
    for a, b in zip(cut, e):
        yield st[a], s[a:b].rstrip("\x01")


def p1(f):
    c = Counter()
    for _, w in eoj(f):
        if len(w) <= 16:
            c[w] += 1
    return c


CAND = None


def p2(f):
    c = Counter()
    prev = ""
    for st, w in eoj(f):
        if not st and prev and len(prev) <= 8:
            for L in range(1, min(9, len(w) + 1)):
                x = prev + w[:L]
                if x in CAND:
                    c[x] += 1
        prev = w
    return c


def merge(cs, mn=1):
    t = Counter()
    for c in cs:
        t.update(c)
    return t


if __name__ == "__main__":
    lex = json.load(open("lex_dict.json"))
    fs = [f for f in glob.glob("lab/*.npz") if "/fw_" in f or "nsmc" in f or "kmhas" in f or "aya" in f]
    fs = sorted(fs)[: int(sys.argv[1])]
    with mp.Pool(12) as p:
        tot = merge(p.imap_unordered(p1, fs, 4))
    print("어절 종류", len(tot), flush=True)
    stem = defaultdict(dict)
    for w, c in tot.items():
        if c < 2 or not W.fullmatch(w):
            continue
        stem[w][""] = stem[w].get("", 0) + c
        for L in range(1, min(5, len(w) - 1)):
            if w[-L:] in SS:
                stem[w[:-L]][w[-L:]] = stem[w[:-L]].get(w[-L:], 0) + c
    import gzip

    tf = {}
    for g in ("kowiki_titles.gz", "kowikt_titles.gz"):
        for l in gzip.open(g, "rt", encoding="utf-8"):
            t = re.sub(r"_\(.*?\)$", "", l.strip()).lower()
            if "_" not in t and t in stem:
                tf[t] = sum(stem[t].values())
    json.dump(tf, open("titlefreq.json", "w"), ensure_ascii=False)
    cand = {}
    for x, d in stem.items():
        if x in lex or len(x) < 2 or len(x) > 10:
            continue
        f = sum(d.values())
        k = sum(1 for s in d if s)
        if f < 25 or k < (4 if len(x) > 2 else 6):
            continue
        # 줄기+조사가 다시 줄기로 잡힌 것
        bad = False
        for j in JX:
            if (
                x.endswith(j)
                and len(x) > len(j)
                and (
                    x[: -len(j)] in lex or len(x) - len(j) >= 2 and sum(stem.get(x[: -len(j)], {}).values()) > f * 1.5
                )
            ):
                bad = True
                break
        if bad:
            continue
        cand[x] = (f, k)
    print("후보", len(cand), flush=True)
    CAND = set(cand)
    with mp.Pool(12) as p:
        sp = merge(p.imap_unordered(p2, fs, 4))
    new = {}
    comp = {}
    for x, (f, k) in cand.items():
        r = sp[x] / f
        if r < 0.25:
            new[x] = f
        elif r < 3:
            comp[x] = f
    print("새말", len(new), "붙임 가능 구", len(comp))
    json.dump(dict(new=new, comp=comp), open("mined.json", "w"), ensure_ascii=False)
