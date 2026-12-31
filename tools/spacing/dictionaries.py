"""국립국어원 사전 3종(CC BY-SA 2.0 KR)에서 갈래별 낱말표와 바르게 띄어 쓴 문장을 뽑는다."""

import os, re, glob, json, multiprocessing as mp, html
from collections import defaultdict

from common import *

os.chdir(f"{WORK}/data")
CD = r"(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?"


def g(tag, s):
    return [html.unescape(x) for x in re.findall(rf"<{tag}>{CD}</{tag}>", s, re.S)]


POS = {
    "명사": "noun",
    "대명사": "det",
    "수사": "det",
    "관형사": "det",
    "부사": "adv",
    "감탄사": "adv",
    "의존 명사": "dep",
    "동사": "verb",
    "형용사": "verb",
    "보조 동사": "verb",
    "보조 형용사": "verb",
    "조사": "josa",
    "어미": "eomi",
    "접사": "suffix",
}
PROPER = {"인명", "지명", "책명", "고유명 일반", "인명·지명"}


def clean(e):
    return re.sub(r"[{}]", "", re.sub(r"<[^>]+>", "", e)).strip()


def dic(path):
    s = open(path, encoding="utf-8").read()
    W = []
    X = []
    od = "opendict" in path
    for it in re.findall(r"<item>(.*?)</item>", s, re.S):
        w = g("word", it.split("<senseInfo>")[0] if od else it)[:1]
        if not w:
            continue
        w = re.sub(r"\d+$", "", w[0])
        typ = g("type", it)
        pos = g("pos", it)
        cat = g("cat", it)
        con = g("conjugation", it) + g("abbreviation", it)
        t0 = typ[0] if typ else ""
        W.append((w, pos, t0, cat, con))
        if od and t0 in ("방언", "옛말", "북한어"):
            continue
        for d in g("definition", it):
            X.append(("def", clean(d)))
        for ex in re.findall(r"<example_info>(.*?)</example_info>", it, re.S):
            if "<source>" in ex:
                continue  # 신문·문학 인용은 쓰지 않는다
            for e in g("example", ex):
                X.append(("ex", clean(e)))
    return W, X


def krd(path):
    s = open(path, encoding="utf-8").read()
    W = []
    X = []
    for it in re.findall(r"<LexicalEntry (.*?)</LexicalEntry>", s, re.S):
        w = re.search(r'att="writtenForm" val="([^"]*)"', it)
        p = re.search(r'att="partOfSpeech" val="([^"]*)"', it)
        if not w:
            continue
        con = re.findall(r'<feat att="type" val="활용" />\s*<feat att="writtenForm" val="([^"]*)"', it)
        W.append((re.sub(r"\d+$", "", w[1]), [p[1]] if p else [], "", [], con))
        for t, b in re.findall(r'<SenseExample>\s*<feat att="type" val="([^"]*)" />(.*?)</SenseExample>', it, re.S):
            for e in re.findall(r'att="example" val="([^"]*)"', b):
                X.append(("kr" + ("대화" if t == "대화" else ""), html.unescape(e).strip()))
    return W, X


if __name__ == "__main__":
    lex = defaultdict(int)
    sent = {}
    fs = sorted(glob.glob("dictx/opendict/*.xml") + glob.glob("dictx/stdict/*.xml"))
    ks = sorted(glob.glob("dictx/krdict/*.xml"))
    ok = re.compile(r"[가-힣A-Za-z0-9]+")
    with mp.Pool(10) as p:
        for W, X in list(p.imap(dic, fs)) + list(p.imap(krd, ks)):
            for w, pos, t0, cat, con in W:
                if t0 == "옛말":
                    continue
                base = w.replace("-", "").replace("ㆍ", "")
                if " " in base:
                    continue
                opt = "^" in base
                base = base.replace("^", "")
                if t0 in ("방언", "북한어") and len(base) < 3:
                    continue
                cl = set()
                for q in pos or ["명사"]:
                    c = POS.get(q.strip("「」").replace("「", "").replace("」", ""))
                    if c:
                        cl.add(c)
                if not cl and opt:
                    cl.add("noun")
                for c in cl:
                    b = base
                    if c == "verb":
                        if not b.endswith("다") or len(b) < 2:
                            continue
                        forms = {b[:-1]} | {re.sub(r"\(.*?\)", "", x).strip() for x in con}
                        for f in forms:
                            f = f.replace(" ", "").replace("-", "")
                            if ok.fullmatch(f) and len(f) <= MAXL:
                                lex[f] |= C["verb"]
                        continue
                    if c == "suffix":
                        c = "prefix" if w.endswith("-") else "suffix"
                    if c == "noun" and opt:
                        c = "comp"
                    elif c == "noun" and set(cat) & PROPER:
                        c = "proper"
                    if ok.fullmatch(b) and len(b) <= MAXL:
                        lex[b] |= C[c]
            for k, x in X:
                if 4 <= len(x) <= 170:
                    sent.setdefault(x, k)
    json.dump(lex, open("lex_dict.json", "w"), ensure_ascii=False)
    from collections import Counter

    print(len(lex), {c: sum(1 for v in lex.values() if v & b) for c, b in C.items()})
    print(Counter(sent.values()))
    with open("dict_sent.txt", "w") as f:
        for x, k in sent.items():
            f.write(k + "\t" + re.sub(r"\s+", " ", x) + "\n")
