"""학습한 모델과 사전을 입력기가 읽는 한 파일(HCTG)로 만들고, 실행 결과를 맞춰 볼 답을 함께 적는다.
사용: export.py models/x.pt out.hctg [--lexicon ...] [--check check.tsv]"""

import os, json, struct, argparse
import numpy as np, torch

from common import *
from infer import Spacer
from network import NT

ap = argparse.ArgumentParser()
A = ap.add_argument
A("model")
A("out")
A("--lexicon", default="data/lexicon.json")
A("--derived", default="data/derived_verbs.json")
A("--whole", default="data/whole_verbs.json")
A("--check")
a = ap.parse_args()
ck = torch.load(a.model, map_location="cpu")
c = ck["cfg"]
m = {k: v.float().numpy() for k, v in ck["model"].items()}
f = open(a.out, "wb")
u = lambda *x: f.write(struct.pack(f"<{len(x)}I", *x))


def mat(x):
    x = x.astype(np.float32)
    s = np.abs(x).max(1) / 127
    s[s == 0] = 1
    q = np.clip(np.rint(x / s[:, None]), -127, 127)
    u(*x.shape)
    f.write(s.astype("<f4").tobytes())
    f.write(q.astype(np.int8).tobytes())
    return (q * s[:, None]).astype(np.float32)


def vec(x):
    u(len(x))
    f.write(x.astype("<f4").tobytes())


f.write(b"HCTG")
u(1)
u(VOCAB, c["emb"], c["lex"], len(CLS), MAXL, c["d"], c["layers"], NT)
Q = {}
E = m["ch.weight"][:VOCAB].copy()
E[0] = 0
Q["ch.weight"] = np.concatenate([mat(E), m["ch.weight"][VOCAB:]])
Q["lx.weight"] = mat(m["lx.weight"])
vec(m["lx.bias"])
for k in ("ls", "le", "us"):
    Q[k + ".weight"] = mat(m[k + ".weight"])
w = m["conv.weight"]
q = mat(w.transpose(0, 2, 1).reshape(len(w), -1))
Q["conv.weight"] = q.reshape(len(w), 3, -1).transpose(0, 2, 1)
vec(m["conv.bias"])
for l in range(c["layers"]):
    for r in ("", "_reverse"):
        Q[f"rnn.weight_ih_l{l}{r}"] = mat(m[f"rnn.weight_ih_l{l}{r}"])
        Q[f"rnn.weight_hh_l{l}{r}"] = mat(m[f"rnn.weight_hh_l{l}{r}"])
        vec(m[f"rnn.bias_ih_l{l}{r}"] + m[f"rnn.bias_hh_l{l}{r}"])
Q["out.weight"] = mat(m["out.weight"])
vec(m["out.bias"])
lex = json.load(open(a.lexicon, encoding="utf-8"))
d = {}
# 규칙만 읽는 표시: 12 합성·파생 용언(제47항), 13 안에서 띄지 않는 새말, 14 한 낱말인 용언
for x in json.load(open(a.derived, encoding="utf-8")):
    lex[x] |= 1 << 12
for x in json.load(open(a.whole, encoding="utf-8")):
    lex[x] = lex.get(x, 0) | 1 << 14
for x, c, fixed in new_words():
    if fixed:
        lex[x] |= 1 << 13
for x, v in lex.items():
    if v and 1 <= len(x) <= MAXL:
        k = int(hash_ids(encode(x))) >> 24
        d[k] = d.get(k, 0) | v
ks = np.array(sorted(d), dtype=np.uint64)
u(len(ks))
f.write(ks.astype("<u8").view(np.uint8).reshape(-1, 8)[:, :5].tobytes())
f.write(np.array([d[int(k)] for k in ks], dtype="<u2").tobytes())
f.close()
print("낱말", len(ks), "크기", os.path.getsize(a.out))
if a.check:
    s = Spacer(a.model, a.lexicon)
    sd = s.net.state_dict()
    for k, v in Q.items():
        sd[k] = torch.from_numpy(np.ascontiguousarray(v))
    s.net.load_state_dict(sd)
    t = [
        "이것",
        "나는학교에간다",
        "어제넷플릭스로영화를세편이나봤어요ㅋㅋ",
        "오늘은 3.14배, iPhone15를사줬다!",
        "먹고싶어하는것같아보여서도와줘버렸다",
        "갓생살려고새벽5시에일어남...",
    ]
    with open(a.check, "w", encoding="utf-8", newline="\n") as g:
        for x in t:
            r = x.replace(" ", "")
            sp = []
            p = 0
            for ch in x:
                if ch == " ":
                    sp.append(p)
                else:
                    p += 1
            P, X, C_, U, TG = s.raw([r], [sp])
            g.write(
                "\t".join(
                    [x]
                    + [" ".join(f"{v:.4f}" for v in z) for z in (P[0], X[0][:, 1], X[0][:, 2], C_[0], U[0])]
                    + [" ".join(map(str, TG[0]))]
                )
                + "\n"
            )
