"""학습한 모델로 띄어 쓴다. 설정(보조 용언, 명사 연쇄)은 자리 종류를 보고 마지막에 적용한다."""

import json
import numpy as np, torch

from common import *
from network import Net, Lexicon, NT


class Spacer:
    def __init__(s, path, lexicon, dev="cpu"):
        ck = torch.load(path, map_location=dev)
        c = ck["cfg"]
        s.dev = dev
        s.net = Net(c["d"], c["layers"], c["emb"], c["lex"], 0).to(dev).eval()
        s.net.load_state_dict(ck["model"])
        s.lx = Lexicon(json.load(open(lexicon, encoding="utf-8")), dev)

    @torch.no_grad()
    def raw(s, texts, given=None):
        enc = [encode(t).astype(np.int64) for t in texts]
        T = max(map(len, enc))
        ids = np.zeros((len(enc), T), np.int64)
        us = np.zeros_like(ids)
        for i, e in enumerate(enc):
            ids[i, : len(e)] = e
        if given:
            for i, g in enumerate(given):
                us[i, list(g)] = 1
        ids = torch.from_numpy(ids).to(s.dev)
        o = s.net(ids, s.lx.match(ids), torch.from_numpy(us).to(s.dev)).float()
        return (
            torch.sigmoid(o[..., 0]).cpu().numpy(),
            o[..., 1:4].softmax(-1).cpu().numpy(),
            torch.sigmoid(o[..., 4]).cpu().numpy(),
            torch.sigmoid(o[..., 5]).cpu().numpy(),
            o[..., 6 : 6 + NT].argmax(-1).cpu().numpy(),
        )

    def space(s, texts, aux="separate", compound="model", th=0.5, bs=256):
        out = []
        for j in range(0, len(texts), bs):
            b = texts[j : j + bs]
            p, a, c, u, t = s.raw(b)
            for i, x in enumerate(b):
                r = x[0]
                for k in range(1, len(x)):
                    y = p[i, k] > th
                    if a[i, k, 1] + a[i, k, 2] > 0.5:
                        y = a[i, k, 2] > a[i, k, 1] or aux == "separate"
                    elif c[i, k] > 0.5 and compound != "model":
                        y = compound == "separate"
                    r += (" " if y else "") + x[k]
                out.append(r)
        return out
