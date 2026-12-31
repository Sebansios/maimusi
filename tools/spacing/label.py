"""선생이 토막 문장마다 매긴 값을 저장한다. label.py <글자 수(백만)>. 멈추면 이어서 한다."""

import sys
from feed import *
from network import Lexicon, NT
from teacher import Big

N = float(sys.argv[1]) * 1000000.0
lx = Lexicon(json.load(open("data/lexicon.json", encoding="utf-8")), dev)
z = torch.load("models/v3-teacher.pt", map_location="cpu")
net = Big(z["cfg"]["layers"])
net.load_state_dict(z["model"])
net.to(dev).half().eval()


class Raw(Source):

    def __init__(s):
        s.ids = np.load("data/pack/noisy.ids.npy", mmap_mode="r")
        h = np.load("data/pack/noisy.h.npy", mmap_mode="r")
        s.y = np.array(h, dtype=np.uint16)
        n = np.load("data/pack/noisy.n.npy").astype(np.int64)
        st = np.concatenate([[0], np.cumsum(n)[:-1]])
        cut = s.y > 0
        cut[st] = True
        b = np.flatnonzero(cut)
        s.fb = np.searchsorted(b, st).astype(np.uint32)
        s.b = np.append(b, len(cut)).astype(np.uint32)
        s.n = len(n)


W = dict(
    dict=0.11,
    fw=0.22,
    kornli=0.03,
    klue=0.04,
    aya=0.005,
    massive=0.02,
    nsmc=0.04,
    kmhas=0.02,
    comm=0.12,
    kc=0.14,
    dc=0.02,
    slang=0.09,
    slangd=0.03,
    noisy=0.115,
)
P = [(Raw() if k == "noisy" else Source(k), w) for k, w in W.items()]
names = list(W)
out = "data/soft"
os.makedirs(out, exist_ok=True)
say("자료", sum((p.n for p, _ in P)))
part = min(20000000.0, N)
t0 = time.time()
tot = 0
for no in range(math.ceil(N / part)):
    if os.path.exists(f"{out}/{no}.done"):
        continue
    r = np.random.default_rng(900 + no)
    I = []
    Y = []
    S = []
    G = []
    Z = []
    c = 0
    while c < part:
        w = np.array([x for _, x in P])
        k = r.multinomial(40960, w / w.sum())
        se = [p.pick(r, m) for (p, _), m in zip(P, k)]
        src = np.repeat(np.arange(len(P)), k)
        st = np.concatenate([x[0] for x in se])
        L = np.minimum(np.concatenate([x[1] for x in se]) - st, 200)
        o = np.argsort(L, kind="stable")
        j = 0
        while j < len(o):
            m = max(8, int(L[o[min(len(o) - 1, j + 30000 // max(8, int(L[o[j]])))]]))
            q = o[j : j + max(16, 30000 // m)]
            j += len(q)
            T = int(L[q].max())
            ids = np.zeros((len(q), T), np.int64)
            y = np.zeros((len(q), T), np.int64)
            g = np.arange(T)[None]
            for kk in np.unique(src[q]):
                h = np.flatnonzero(src[q] == kk)
                p = P[kk][0]
                ok = g < L[q[h]][:, None]
                ix = np.minimum(st[q[h]][:, None] + g, len(p.ids) - 1)
                ids[h] = p.ids[ix] * ok
                y[h] = p.y[ix] * ok
            ids = torch.from_numpy(ids).to(dev)
            y = torch.from_numpy(y).to(dev)
            l = torch.from_numpy(L[q]).to(dev)[:, None]
            g = torch.arange(T, device=dev)[None]
            u = torch.rand(len(q), 1, device=dev)
            pun = ids == END
            keep = (ids > 0) & ~(pun & ((u < 0.25) | (u < 0.6) & (g >= l - 3)))
            od = torch.argsort((~keep).to(torch.uint8), dim=1, stable=True)
            ids = torch.gather(ids * keep, 1, od)
            y = torch.gather(y * keep, 1, od)
            n = (ids > 0).sum(1)
            good = n >= 2
            ids, y, n = (ids[good], y[good], n[good])
            s0 = torch.from_numpy(src[q]).to(dev)[good]
            if not len(ids):
                continue
            with torch.no_grad(), half():
                f = net(ids, lx.match(ids), torch.zeros_like(ids))
            f = f.float()
            v = ids > 0
            raw = (s0 == names.index("noisy"))[:, None]
            sp = f[..., 0].clamp(-8, 8)
            ax = f[..., 1:4].softmax(-1)
            hy = (
                f[..., 1:4].argmax(-1) << 2
                | (f[..., 4] > 0).long() << 4
                | (f[..., 5] > 0).long() << 5
                | (f[..., 6 + NT] > 0).long() << 6
                | f[..., 6 : 6 + NT].argmax(-1) << 8
            )
            # 댓글은 사람이 띈 자리를 채점에서 빼고 선생 값만 쓴다
            y = torch.where(raw, y & 1 | 2 | hy, y)
            I.append(ids[v].cpu().numpy().astype(np.uint16))
            Y.append(y[v].cpu().numpy().astype(np.uint16))
            S.append(((sp + 8) * 255 / 16).round()[v].cpu().numpy().astype(np.uint8))
            G.append((ax[..., 1:] * 255).round()[v].cpu().numpy().astype(np.uint8))
            Z.append(n.cpu().numpy().astype(np.int32))
            c += len(I[-1])
    for a, b in (("ids", I), ("y", Y), ("s", S), ("a", G), ("n", Z)):
        np.save(f"{out}/{no}.{a}.npy", np.concatenate(b))
    open(f"{out}/{no}.done", "w").close()
    tot += c
    say("묶음", no, f"{tot / 1000000.0:.0f}백만 글자", f"{tot / (time.time() - t0) / 1000:.0f}천 글자/초")
say("LABEL_DONE")
