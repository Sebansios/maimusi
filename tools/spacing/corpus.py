"""공개 말뭉치를 읽어 글자별 정답(띔, 보조 용언, 명사 연쇄, 품사)을 만든다. 원문은 저장하지 않고 글자 번호만 둔다.

사람이 쓴 띄어쓰기를 바탕으로 하되, 띄어 쓴 글을 Kiwi로 분석해 문법으로 확실한 잘못(할수있다, 학교 에)만 고치거나 가린다.
"""

import sys, os, re, glob, json, random, multiprocessing as mp
import numpy as np

from common import *

os.chdir(WORK)
HAN = re.compile("[가-힣]")
BAD = re.compile(r"https?:|www\.|[@<>{}\\|_=]|[一-鿿]{3,}|[぀-ヿ]{2,}|\.(?:com|net|kr|jpg|png)")
SPLIT = re.compile(r"(?<=[.?!…~])\s+|\n+|\t+| {3,}|(?<=[.?!])(?=[가-힣]{2,} )")
CASUAL = re.compile(
    r'(?:[ㅋㅎㅠㅜ]+|요|죠|쥬|네|냐|니|지|어|아|야|까|게|래|자|듯|데|고|임|함|음|됨|삼|셈|걸|거|봐|줘|해|돼|와|워|져|려|겨|켜|여|나|군|구나|거든|잖아|ㅇㅇ)[.?!~^…)"’”\s]*$'
)
AUX_NNB = {"만", "듯", "법", "척", "체", "성", "뻔", "양", "듯이"}
STRONG_J = {
    "을",
    "를",
    "에서",
    "에게",
    "한테",
    "까지",
    "부터",
    "으로",
    "께서",
    "처럼",
    "보다",
    "마다",
    "조차",
    "밖에",
    "이랑",
    "에서는",
    "에는",
}
EC_VX = {
    ("지", "않"),
    ("지", "말"),
    ("지", "못하"),
    ("고", "있"),
    ("고", "싶"),
    ("고", "말"),
    ("게", "되"),
    ("어야", "하"),
    ("아야", "하"),
    ("어야", "되"),
    ("아야", "되"),
}
DERIV = ("답", "스럽", "롭", "하", "거리", "대", "뜨리", "트리")
kiwi = None


def init():
    global kiwi
    from kiwipiepy import Kiwi

    kiwi = Kiwi(num_workers=1, model_type="cong")
    kiwi.tokenize("준비")


def label(text):
    """(ids, y) 또는 None. y는 비트: 0 띔 · 1 채점 가림 · 2-3 보조(1 붙임 허용, 2 불허) · 4 명사 연쇄 · 5 수+단위 · 6 형태소 시작 · 8-12 품사"""
    text = text.strip()
    raw = text.replace(" ", "")
    if not 2 <= len(raw) <= 150 or any(ord(c) > 0xFFFF for c in raw):
        return None
    toks = [t for t in kiwi.tokenize(text)]
    off = []
    p = 0
    for c in text:
        off.append(p)
        if c != " ":
            p += 1
    off.append(p)
    n = len(raw)
    human = np.zeros(n + 1, bool)
    pos = 0
    for c in text:
        if c == " ":
            human[pos] = True
        else:
            pos += 1
    human[0] = False
    y = np.zeros(n, np.uint32)
    sp = human[:n].copy()
    mask = np.zeros(n, bool)
    aux = np.zeros(n, np.uint8)
    comp = np.zeros(n, bool)
    unit = np.zeros(n, bool)
    fixes = 0
    bound = 0
    S = [(off[t.start], off[min(len(text), t.start + t.len)], t.form, t.tag.split("-")[0]) for t in toks]
    for a, b, f, tag in S:
        if b > a:
            y[a:b] = (y[a:b] & ~np.uint32(31 << 8)) | np.uint32(coarse(tag) << 8)
            y[a] |= np.uint32(64)

    def eoj_start(i):
        j = i
        while j > 0 and not sp[j]:
            j -= 1
        return j

    for k in range(1, len(S)):
        a0, b0, f0, t0 = S[k - 1]
        a, b, f, t = S[k]
        if a <= 0 or a >= n or b <= a:
            continue
        if b0 != a:
            continue  # 한 글자에 형태소가 둘 걸친 자리(갈=가+ㄹ)
        glued = not human[a]
        spaced = not glued
        nou = t in ("NNG", "NNP", "NP", "NR", "XR", "SL", "SH")
        ver = t in ("VV", "VA")
        if t == "VX" and f in ("지", "하") and t0 == "EC" and f0 in ("어", "아"):  # 느껴지다, 예뻐하다: 늘 붙인다
            if spaced and f == "지":
                sp[a] = False
                fixes += 1
            elif spaced:
                mask[a] = True
            continue
        # 보조 용언
        if (t == "VX" or (t == "VV" and f == "보이")) and f not in ("하", "지") and t0 == "EC" and f0 in ("어", "아"):
            s = eoj_start(a - 1) if a > 1 else 0
            # 바로 앞 본용언의 형태
            q = k - 1
            while q > 0 and S[q - 1][0] >= s:
                q -= 1
            main = [x for x in S[q:k] if x[3].startswith("V") or x[3] in ("XSV", "XSA")]
            ok = bool(main) and not any(x[3] == "VX" for x in main)
            if ok and a - s > 2:
                ok = len(main) == 1 and main[0][3] not in ("XSV", "XSA") and not main[0][2].endswith(DERIV)
            aux[a] = 1 if ok else 2
            continue
        if (
            t == "NNB"
            and f in AUX_NNB
            and t0 == "ETM"
            and k + 1 < len(S)
            and S[k + 1][2] in ("하", "싶")
            and S[k + 1][3] in ("XSV", "XSA", "VV", "VA", "VX")
        ):
            s = eoj_start(a - 1) if a > 1 else 0
            aux[a] = 1 if a - s <= 3 else 2
            continue
        if t0 == "NNB" and f0 in AUX_NNB and f in ("하", "싶") and k >= 2 and S[k - 2][3] == "ETM":
            if spaced:
                sp[a] = False
                fixes += 1
            continue
        if t0 == "SN" and t in ("NNB", "NNG", "NR"):
            unit[a] = True
            continue
        if t0 in ("NNG", "NNP", "XR", "SL", "SH") and t in ("NNG", "NNP", "XR", "SL", "SH"):
            comp[a] = True
            bound += spaced
            continue
        if glued:
            must = False
            doubt = False
            content = nou or ver or t in ("MM", "MAG", "MAJ", "IC", "NNB", "SN")
            if t0 == "ETM" and (content or t == "VX"):
                must = f in ("것", "거", "수", "줄", "적", "리", "때문", "뻔")
                doubt = not must
            elif t0.startswith("J") and content:
                must = f0 in STRONG_J
                doubt = not must
            elif t0 == "EC" and (content or t == "VX"):
                must = (
                    (f0, f) in EC_VX
                    or f0
                    in (
                        "는데",
                        "은데",
                        "ᆫ데",
                        "으면",
                        "면",
                        "어서",
                        "아서",
                        "려고",
                        "으려고",
                        "지만",
                        "니까",
                        "으니까",
                        "다가",
                        "면서",
                        "으면서",
                    )
                    and ver
                )
                doubt = not must
            elif t0 == "EF" and (content or t == "VX"):
                doubt = True
            elif t0 == "MM" and content:
                must = f in ("것", "거", "때문") and f0 not in ("까짓", "별", "한")
                doubt = not must
            elif t0 == "NNB" and (ver or t == "VX"):
                must = f0 in ("수", "것", "거", "줄", "적", "리")
                doubt = not must
            elif t == "NNB" and f in ("때문", "등"):
                must = True
            elif t0 in ("MAG", "MAJ", "IC") and content:
                doubt = True
            elif t0 in ("NNG", "NNP", "NP", "XR", "NNB") and (ver or nou and t0 == "NP"):
                doubt = True  # 밥먹다: 사람마다 다르다
            elif t0 in ("SN", "NR") and t == "NNB":
                doubt = True
            if doubt:
                mask[a] = True
            if must:
                sp[a] = True
                fixes += 1
        else:
            bound += 1
            wrong = False
            if (
                t.startswith("J") or t in ("EP", "EF", "EC", "ETM", "ETN", "XSV", "XSA", "XSN", "VCP")
            ) and not t0.startswith("S"):
                wrong = True
            if wrong:
                if (
                    t.startswith("J")
                    and f in ("이", "가", "은", "는", "도", "만", "과", "와", "로", "을", "를", "에", "의")
                    or t[0] == "E"
                    or t in ("XSV", "XSA", "VCP", "XSN")
                ):
                    sp[a] = False
                fixes += 1
                mask[a] = t in ("XSN",)
            elif f == "하" and t == "VV" and t0 in ("NNG", "XR"):
                mask[a] = True  # 확인 하다
    # 형태소 안쪽을 사람이 띄운 자리
    for a, b, f, t in S:
        for i in range(a + 1, b):
            if human[i]:
                mask[i] = True
                fixes += 1
    if fixes > 1 + n // 18:
        return None
    if n > 18 and sp.sum() * 9 < n:
        return None
    y |= (
        sp.astype(np.uint32)
        | (mask.astype(np.uint32) << 1)
        | (aux.astype(np.uint32) << 2)
        | (comp.astype(np.uint32) << 4)
        | (unit.astype(np.uint32) << 5)
    )
    y[0] &= ~np.uint32(63)
    return encode(raw), y.astype(np.uint16)


def lines_fw(path, rg):
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(path)
    rnd = random.Random(rg)
    for t in pf.read_row_group(rg, columns=["text"])["text"].to_pylist():
        parts = [x.strip() for x in SPLIT.split(t) if x]
        good = [x for x in parts if 4 <= len(x) <= 190 and len(HAN.findall(x)) * 2 > len(x) and not BAD.search(x)]
        if len(good) < 3:
            continue
        # 띄어쓰기를 거의 안 하는 글은 문서째 버린다
        j = "".join(good)
        if j.count(" ") * 6.5 < len(j):
            continue
        cas = [x for x in good if CASUAL.search(x)]
        rnd.shuffle(cas)
        rest = [x for x in good if not CASUAL.search(x)]
        rnd.shuffle(rest)
        yield from cas[:14]
        yield from rest[:3]


COMM = re.compile(
    r"https?://(?:[\w-]+\.)*(?:dcinside\.com|fmkorea\.com|ruliweb\.com|theqoo\.net|nate\.com|instiz\.net|todayhumor\.co\.kr|mlbpark\.donga\.com|clien\.net|ppomppu\.co\.kr|inven\.co\.kr|bobaedream\.co\.kr|dogdrip\.net|arca\.live|ilbe\.com|etoland\.co\.kr|humoruniv\.com|82cook\.com|dvdprime\.com|pgr21\.com|fomos\.kr|slrclub\.com|quasarzone\.com|okky\.kr|twitter\.com|instagram\.com|ygosu\.com|hygall\.com|cafe\.daum\.net|cafe\.naver\.com|kin\.naver\.com|damoang\.net|parkoz\.com|coolenjoy\.net)/"
)


def lines_comm(path, part):
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(path)
    for g in range(part[0], pf.num_row_groups, part[1]):
        t = pf.read_row_group(g, columns=["url", "text"])
        for u, x in zip(t["url"].to_pylist(), t["text"].to_pylist()):
            if COMM.match(u):
                for q in SPLIT.split(x):
                    if q and 4 <= len(q) <= 190 and len(HAN.findall(q)) * 2 > len(q) and not BAD.search(q):
                        yield q


def lines_cmt(path, part):
    """댓글. 공백이 드문 글은 띄어쓰기를 믿을 수 없으니 따로 모은다."""
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(path)
    col = "text" if "text" in pf.schema_arrow.names else pf.schema_arrow.names[0]
    for g in range(part[0], pf.num_row_groups, part[1]):
        for x in pf.read_row_group(g, columns=[col])[col].to_pylist():
            if not x:
                continue
            for q in SPLIT.split(x):
                if q and 4 <= len(q) <= 160 and len(HAN.findall(q)) * 2 > len(q) and not BAD.search(q):
                    yield q


def lines_small(name):
    import pyarrow.parquet as pq

    if name == "kornli":
        for f in ("kornli_multi", "kornli_snli"):
            t = pq.read_table(f"data/{f}.parquet")
            r = random.Random(1)
            for col in ("premise", "hypothesis"):
                for x in t[col].to_pylist():
                    if r.random() < (0.25 if col == "premise" else 0.5):
                        yield x
    elif name == "klue":
        for f in ("dp", "nli", "sts", "ner", "re"):
            t = pq.read_table(f"data/klue_{f}.parquet")
            for col in t.column_names:
                if (
                    col in ("sentence", "premise", "hypothesis", "sentence1", "sentence2")
                    and str(t[col].type) == "string"
                ):
                    for x in t[col].to_pylist():
                        yield re.sub(r"<([^:<>]+):[A-Z]+>", r"\1", x)
    elif name == "massive" and not os.path.exists("data/massive.tar.gz"):
        return
    elif name == "massive":
        import tarfile

        with tarfile.open("data/massive.tar.gz") as z:
            for m in z:
                if m.name.endswith("ko-KR.jsonl"):
                    for l in z.extractfile(m):
                        yield json.loads(l)["utt"]
    elif name == "aya":
        t = pq.read_table("data/aya.parquet").to_pylist()
        for r in t:
            if r["language_code"] == "kor":
                for x in SPLIT.split(r["inputs"] + "\n" + r["targets"]):
                    yield x
    elif name == "dict":
        r = random.Random(7)
        for l in open("data/dict_sent.txt", encoding="utf-8"):
            k, x = l.rstrip("\n").split("\t")
            if k != "def" or r.random() < 0.45:
                yield x
    elif name == "nsmc":
        for l in open("data/nsmc.txt", encoding="utf-8"):
            p = l.rstrip("\n").split("\t")
            if len(p) == 3 and p[0] != "id":
                yield from SPLIT.split(p[1])
    elif name == "nikl":
        import gzip

        yield from gzip.open("data/nikl/train.gz", "rt", encoding="utf-8")
    elif name == "kmhas":
        for s in ("train", "valid", "test"):
            for l in open(f"data/kmhas_{s}.txt", encoding="utf-8"):
                p = l.rstrip("\n").split("\t")
                yield p[0].strip('"')


def work(job):
    kind, a, b = job
    ids = []
    ys = []
    ln = []
    seen = set()
    src = (
        lines_fw(a, b)
        if kind == "fw"
        else lines_comm(a, b) if kind == "comm" else lines_cmt(a, b) if kind == "cmt" else lines_small(a)
    )
    rid = []
    rh = []
    rn = []
    web = kind in ("comm", "cmt")
    if kind == "small":
        src = (x for i, x in enumerate(src) if i % b[1] == b[0])
    for x in src:
        if not x or not HAN.search(x):
            continue
        x = re.sub(r"\s+", " ", x).strip()
        h = hash(x.replace(" ", ""))
        if h in seen:
            continue
        seen.add(h)
        if web:
            w = x.split(" ")
            q = "".join(w)
            L = len(q)
            if L > 8 and (L / len(w) > 4.6 or max(map(len, w)) > 11):
                if L <= 130 and all(ord(c) < 0x10000 for c in q):
                    sp = np.zeros(L, np.uint8)
                    z = 0
                    for e in w[:-1]:
                        z += len(e)
                        sp[z] = 1
                    rid.append(encode(q))
                    rh.append(sp)
                    rn.append(L)
                continue
            if len(ln) >= int(os.environ.get("CAP", "100000000")):
                continue
        try:
            r = label(x)
        except Exception:
            r = None
        if r is None:
            continue
        ids.append(r[0])
        ys.append(r[1])
        ln.append(len(r[0]))
    tag = f'{kind}_{os.path.basename(str(a)).split(".")[0]}_{b if kind=="fw" else b[0]}'
    if rid:
        os.makedirs("data/noisy", exist_ok=True)
        np.savez(f"data/noisy/{tag}.npz", ids=np.concatenate(rid), h=np.concatenate(rh), n=np.array(rn, np.int32))
    if ids:
        np.savez(
            f"{'data/nikl' if a=='nikl' else 'data/lab'}/{tag}.npz",
            ids=np.concatenate(ids),
            y=np.concatenate(ys),
            n=np.array(ln, np.int32),
        )
    return tag, len(ln)


if __name__ == "__main__":
    import pyarrow.parquet as pq

    os.makedirs("data/lab", exist_ok=True)
    jobs = []
    if sys.argv[1] == "nikl":
        jobs = [("small", "nikl", (i, 32)) for i in range(32)]
    elif sys.argv[1] == "web":
        jobs = (
            [("cmt", "data/dc.parquet", (0, 1))]
            + [("comm", f, (i, 8)) for f in sorted(glob.glob("data/fw_*.parquet")) for i in range(8)]
            + [("cmt", f, (i, 12)) for f in sorted(glob.glob("data/kc_*.parquet")) for i in range(12)]
        )
    elif sys.argv[1] == "small":
        for s, k in (("dict", 8), ("kornli", 6), ("klue", 3), ("massive", 1), ("aya", 1), ("nsmc", 4), ("kmhas", 2)):
            jobs += [("small", s, (i, k)) for i in range(k)]
    else:
        for f in sys.argv[2:]:
            n = pq.ParquetFile(f).num_row_groups
            jobs += [("fw", f, i) for i in range(n)]
        random.Random(0).shuffle(jobs)
        jobs = [
            j for f in sys.argv[2:] for j in [j for j in jobs if j[1] == f][: int(os.environ.get("JOBS", "100000"))]
        ]
        random.Random(1).shuffle(jobs)
    with mp.Pool(int(os.environ.get("P", "14")), init) as pool:
        tot = 0
        for t, n in pool.imap_unordered(work, jobs):
            tot += n
            print(t, n, tot, flush=True)
