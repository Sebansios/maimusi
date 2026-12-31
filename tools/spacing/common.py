"""글자 번호, 품사 묶음, 자리 종류. 학습과 실행이 같은 표를 쓴다."""

import os
import numpy as np

# 원자료·라벨·모델을 두는 폴더. 저장소 밖에 둔다.
WORK = os.path.abspath(os.path.expanduser(os.environ.get("SPACING_WORK", "spacing-work")))

TAGS = [
    "PAD",
    "NNG",
    "NNP",
    "NNB",
    "NR",
    "NP",
    "SL",
    "SN",
    "VV",
    "VA",
    "VX",
    "VC",
    "MM",
    "MA",
    "IC",
    "JK",
    "JX",
    "EP",
    "EF",
    "EC",
    "ETN",
    "ETM",
    "XP",
    "XSN",
    "XSV",
    "XR",
    "SY",
]
T = {t: i for i, t in enumerate(TAGS)}


def coarse(tag):
    tag = tag.split("-")[0]
    if tag in T:
        return T[tag]
    if tag in ("VCP", "VCN"):
        return T["VC"]
    if tag in ("MAG", "MAJ"):
        return T["MA"]
    if tag == "JC":
        return T["JX"]
    if tag.startswith("JK"):
        return T["JK"]
    if tag == "XPN":
        return T["XP"]
    if tag in ("XSV", "XSA", "XSM"):
        return T["XSV"]
    if tag in ("SH",):
        return T["SL"]
    if tag == "UN":
        return T["NNG"]
    return T["SY"]


# 글자 번호: 1..11172 음절, 11173.. 자모 51, 그 뒤 로마자 26(대소문자 구분 없음), 숫자 1, 닫는 문장부호, 기타 부호, 기타 글자
JAMO0 = 11173
LAT0 = JAMO0 + 51
DIG = LAT0 + 26
END = DIG + 1
SYM = END + 1
OTH = SYM + 1
VOCAB = OTH + 1


def cid(c):
    o = ord(c)
    if 0xAC00 <= o <= 0xD7A3:
        return o - 0xAC00 + 1
    if 0x3131 <= o <= 0x3163:
        return JAMO0 + o - 0x3131
    if "a" <= c <= "z":
        return LAT0 + o - 97
    if "A" <= c <= "Z":
        return LAT0 + o - 65
    if c.isdigit():
        return DIG
    if c in ".,?!…。、？！，~":
        return END
    if c.isalpha():
        return OTH
    return SYM


TABLE = np.array([cid(chr(i)) if not 0xD800 <= i < 0xE000 else SYM for i in range(0x10000)], dtype=np.uint16)


def encode(s):
    a = np.frombuffer(s.encode("utf-16-le"), dtype=np.uint16)
    return TABLE[a]


# 낱말 해시: 길이별 다항 해시(64비트). Rust 실행부와 같다.
MUL = np.uint64(0x9E3779B97F4A7C15)


def mix(h):
    h = h ^ (h >> np.uint64(29))
    h = h * np.uint64(0xBF58476D1CE4E5B9)
    return h ^ (h >> np.uint64(32))


def hash_ids(ids):
    h = np.uint64(len(ids))
    with np.errstate(over="ignore"):
        for i in ids:
            h = (h * MUL) + np.uint64(int(i) + 1)
        return mix(h)


def rolling(ids, L):
    """ids 전체에서 길이 L인 모든 자리의 해시(끝 L-1개는 쓰지 않는다)."""
    n = len(ids)
    h = np.full(n, np.uint64(L), dtype=np.uint64)
    a = ids.astype(np.uint64) + np.uint64(1)
    with np.errstate(over="ignore"):
        for k in range(L):
            s = np.zeros(n, np.uint64)
            s[: n - k] = a[k:]
            h = h * MUL + s
        return mix(h)


# 사전 갈래(비트)
CLS = ["noun", "proper", "new", "adv", "det", "dep", "verb", "comp", "josa", "eomi", "suffix", "prefix"]
C = {c: 1 << i for i, c in enumerate(CLS)}
MAXL = 12


def word_lines():
    """new_words.txt의 (줄 갈래, 낱말들)"""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "new_words.txt")
    for line in open(path, encoding="utf-8"):
        if not line.startswith("#"):
            kind, _, rest = line.lower().rpartition(":")
            yield kind, rest.split()


def new_words():
    """직접 적은 새말: (낱말, 갈래, 안에서 띄지 않는가). 이름씨는 세 글자부터 띄지 않는다."""
    for kind, words in word_lines():
        for w in words:
            if len(w) <= MAXL:
                yield w, {"": C["new"], "one": C["noun"], "alone": C["adv"]}.get(kind, C["verb"]), kind in ("fixed", "one", "alone") or not kind and len(w) > 2
