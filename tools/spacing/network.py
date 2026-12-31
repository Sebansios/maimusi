"""글자 단위 띄어쓰기 모델. 입력: 글자, 사전 일치(갈래별 시작/안/끝), 사용자가 이미 띈 자리. 출력: 띔, 보조 용언, 명사 연쇄, 수+단위, 품사."""

import numpy as np, torch, torch.nn as nn, torch.nn.functional as F

from common import *

NC = len(CLS)
NT = len(TAGS)
M64 = 0x9E3779B97F4A7C15 - 2**64
MB = 0xBF58476D1CE4E5B9 - 2**64


def lsr(h, k):
    return (h >> k) & ((1 << (64 - k)) - 1)


def mixt(h):
    h = h ^ lsr(h, 29)
    h = h * MB
    return h ^ lsr(h, 32)


class Lexicon:
    def __init__(s, words, dev):
        ks = []
        vs = []
        for w, v in words.items():
            if 1 <= len(w) <= MAXL and v:
                ks.append(int(np.int64(hash_ids(encode(w)))))
                vs.append(v)
        k = torch.tensor(ks, dtype=torch.int64)
        v = torch.tensor(vs, dtype=torch.int32)
        k, o = k.sort()
        s.k = k.to(dev)
        s.v = v[o].to(dev)
        s.n = len(ks)

    def match(s, ids):
        """(B,T) -> (B,T,MAXL) 갈래 비트. ids 0은 빈칸."""
        B, Tn = ids.shape
        a = ids.long() + 1
        out = []
        dead = ids == 0
        for L in range(1, MAXL + 1):
            h = torch.full((B, Tn), L, dtype=torch.int64, device=ids.device)
            d = torch.zeros_like(dead)
            for k in range(L):
                sh = F.pad(a, (0, k))[:, k:]
                h = h * M64 + sh
                d |= F.pad(dead, (0, k), value=True)[:, k:]
            h = mixt(h)
            i = torch.searchsorted(s.k, h).clamp(max=s.n - 1)
            m = torch.where((s.k[i] == h) & ~d, s.v[i], 0)
            out.append(m)
        return torch.stack(out, -1)


def shr(x, k):
    return F.pad(x, (k, 0))[:, : x.shape[1]] if k else x


def lexfeat(m):
    """갈래별 시작/안/끝 비트와, 이름씨꼴의 가장 긴 일치 길이."""
    B = torch.zeros_like(m[..., 0])
    I = B.clone()
    E = B.clone()
    S = m[..., 0]
    noun = C["noun"] | C["proper"] | C["new"] | C["comp"] | C["adv"] | C["det"]
    ls = torch.zeros_like(B)
    le = torch.zeros_like(B)
    for L in range(2, MAXL + 1):
        x = m[..., L - 1]
        B = B | x
        e = shr(x, L - 1)
        E = E | e
        for k in range(1, L - 1):
            I = I | shr(x, k)
        ls = torch.where((x & noun) > 0, L, ls)
        le = torch.where((e & noun) > 0, L, le)
    bits = torch.stack([(z >> c) & 1 for z in (B, I, E, S) for c in range(NC)], -1).float()
    return bits, ls.long(), le.long()


class Net(nn.Module):
    def __init__(s, d=256, layers=2, emb=64, lex=48, drop=0.1):
        super().__init__()
        s.cfg = dict(kind="lstm", d=d, layers=layers, emb=emb, lex=lex)
        s.ch = nn.Embedding(VOCAB + 1, emb, padding_idx=0)
        s.lx = nn.Linear(4 * NC, lex)
        s.ls = nn.Embedding(MAXL + 1, 8)
        s.le = nn.Embedding(MAXL + 1, 8)
        s.us = nn.Embedding(2, 8)
        w = emb + lex + 24
        s.dp = nn.Dropout(drop)
        s.conv = nn.Conv1d(w, d, 3, padding=1)
        s.rnn = nn.LSTM(d, d, layers, batch_first=True, bidirectional=True, dropout=drop if layers > 1 else 0)
        o = 2 * d
        s.out = nn.Linear(o, 1 + 3 + 1 + 1 + NT + 1)

    def forward(s, ids, m, us, keep=None):
        b, ls, le = lexfeat(m)
        if keep is not None:
            b = b * keep[:, None, None]
            ls = ls * keep[:, None].long()
            le = le * keep[:, None].long()
        x = torch.cat([s.ch(ids), s.lx(b), s.ls(ls), s.le(le), s.us(us)], -1)
        pad = ids == 0
        x = s.dp(x) * (~pad)[..., None]
        x = F.gelu(s.conv(x.transpose(1, 2)), approximate="tanh").transpose(1, 2)
        n = (~pad).sum(1).cpu()
        p = nn.utils.rnn.pack_padded_sequence(x, n, batch_first=True, enforce_sorted=False)
        x, _ = s.rnn(p)
        x, _ = nn.utils.rnn.pad_packed_sequence(x, batch_first=True, total_length=ids.shape[1])
        return s.out(s.dp(x))


def losses(o, y, ids):
    valid = ids > 0
    pos = valid.clone()
    pos[:, 0] = False
    sp = (y & 1).float()
    mk = (y >> 1) & 1
    aux = (y >> 2) & 3
    cm = ((y >> 4) & 1).float()
    un = ((y >> 5) & 1).float()
    tg = (y >> 8) & 31
    stt = ((y >> 6) & 1).float()
    w = (pos & (mk == 0)).float()
    w = w * torch.where(aux > 0, 0.3, 1.0)
    lsp = (F.binary_cross_entropy_with_logits(o[..., 0], sp, reduction="none") * w).sum() / w.sum()
    p = pos.float()
    la = (F.cross_entropy(o[..., 1:4].transpose(1, 2), aux.clamp(max=2), reduction="none") * p).sum() / p.sum()
    lc = (F.binary_cross_entropy_with_logits(o[..., 4], cm, reduction="none") * p).sum() / p.sum()
    lu = (F.binary_cross_entropy_with_logits(o[..., 5], un, reduction="none") * p).sum() / p.sum()
    v = valid.float()
    lt = (
        F.cross_entropy(o[..., 6 : 6 + NT].transpose(1, 2), tg.clamp(max=NT - 1), reduction="none") * v
    ).sum() / v.sum()
    lb = (F.binary_cross_entropy_with_logits(o[..., 6 + NT], stt, reduction="none") * v).sum() / v.sum()
    return lsp, la, lc, lu, lt, lb
