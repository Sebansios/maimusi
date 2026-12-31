"""저장해 둔 선생 값으로 입력기에 넣을 작은 모델을 학습한다."""

import argparse, glob
from feed import *
from network import Net, Lexicon, losses
from noise import noise

ap = argparse.ArgumentParser()
A = ap.add_argument
A("--minutes", type=float, default=110)
A("--name", default="student")
A("--d", type=int, default=512)
A("--emb", type=int, default=64)
A("--chars", type=int, default=24000)
A("--lr", type=float, default=0.002)
A("--bench", type=int, default=0)
a = ap.parse_args()


class Soft:

    def __init__(s, no):
        f = "data/soft" + f"/{no}."
        s.ids, s.y, s.s, s.a = (np.load(f + k + ".npy", mmap_mode="r") for k in ("ids", "y", "s", "a"))
        s.n = np.load(f + "n.npy").astype(np.int64)
        s.st = np.concatenate([[0], np.cumsum(s.n)[:-1]])


# 늘여 쓴 말: 하니까아, 너어무, 존마앗. 끼운 글자는 앞말에 붙고 품사는 앞 글자를 따른다. 가운뎃소리 -> 늘일 때 쓰는 소리
LONG = np.array([0, 1, 0, 1, 4, 5, 4, 5, 8, 0, 1, 5, 8, 13, 4, 5, 20, 13, 18, 20, 20], np.int64)


def stretch(row, n, r):
    ids, y, s, a = row
    k0 = ids[:n].astype(np.int64) - 1
    hang = (k0 >= 0) & (k0 < 11172)
    start = np.append(s[1:n] > 127, True)
    w = np.where(hang, np.where(start, 1.0, 0.12), 0.0)
    if w.sum() == 0:
        return (row, n)
    at = np.unique(r.choice(n, size=int(r.integers(1, 3)), p=w / w.sum()))
    c = r.choice([1, 1, 1, 2, 2, 3], size=len(at))
    src = []
    new = []
    for i in range(n):
        src.append(i)
        new.append(int(ids[i]))
        h = np.flatnonzero(at == i)
        if len(h) and hang[i]:
            k = int(k0[i])
            f = k % 28
            v = k // 28 % 21
            o = 11 * 588 + int(LONG[v]) * 28
            m = int(c[h[0]])
            if f:
                new[-1] = k - f + 1
            for q in range(m):
                src.append(-i - 1)
                new.append(o + (f if q == m - 1 else 0) + 1)
    src = np.array(src)
    ins = src < 0
    j = np.where(ins, -src - 1, src)
    y2 = y[j].copy()
    s2 = s[j].copy()
    a2 = a[j].copy()
    y2[ins] &= ~127
    s2[ins] = 0
    a2[ins] = 0
    return ((np.array(new, ids.dtype), y2, s2, a2), len(src))


def stream(parts, chars, seed):
    r = np.random.default_rng(seed)
    w = np.array([len(p.n) for p in parts], float)
    w /= w.sum()
    N = 40960
    while True:
        c = r.multinomial(N, w)
        S = np.repeat(np.arange(len(parts)), c)
        k = np.concatenate([r.integers(0, len(p.n), m) for p, m in zip(parts, c)])
        L = np.concatenate([p.n[k[S == i]] for i, p in enumerate(parts)])
        st = np.concatenate([p.st[k[S == i]] for i, p in enumerate(parts)])
        o = np.argsort(L, kind="stable")
        j = 0
        out = []
        while j < N:
            m = max(8, int(L[o[min(N - 1, j + chars // max(8, int(L[o[j]])))]]))
            e = min(N, j + max(16, chars // m))
            out.append(o[j:e])
            j = e
        r.shuffle(out)
        for q in out:
            T = int(L[q].max())
            g = np.arange(T)[None]
            z = [
                np.zeros((len(q), T), np.int32),
                np.zeros((len(q), T), np.int32),
                np.zeros((len(q), T), np.uint8),
                np.zeros((len(q), T, 2), np.uint8),
            ]
            for i in np.unique(S[q]):
                h = np.flatnonzero(S[q] == i)
                p = parts[i]
                ok = g < L[q[h]][:, None]
                ix = np.minimum(st[q[h]][:, None] + g, len(p.ids) - 1)
                z[0][h] = p.ids[ix] * ok
                z[1][h] = p.y[ix] * ok
                z[2][h] = p.s[ix] * ok
                z[3][h] = p.a[ix] * ok[..., None]
            for i in np.flatnonzero(r.random(len(q)) < 0.07):
                n = int(L[q[i]])
                row, m = stretch([x[i] for x in z], n, r)
                if m > n:
                    if m > z[0].shape[1]:
                        z = [
                            np.concatenate([x, np.zeros((x.shape[0], m - x.shape[1]) + x.shape[2:], x.dtype)], 1)
                            for x in z
                        ]
                    for x, v in zip(z, row):
                        x[i, :m] = v[:m]
            yield [torch.from_numpy(x).pin_memory().to(dev, non_blocking=True) for x in z]


if __name__ == "__main__":
    lx = Lexicon(json.load(open("data/lexicon.json", encoding="utf-8")), dev)
    D = [Soft(i) for i in sorted((int(os.path.basename(f)[:-5]) for f in glob.glob("data/soft" + "/*.done")))]
    if not D:
        raise SystemExit("data/soft가 비어 있습니다. label.py를 먼저 실행하세요.")
    net = Net(a.d, 2, a.emb, 48, 0.05).to(dev)
    say(
        a.name,
        f"{sum((p.numel() for p in net.parameters())) / 1000000.0:.2f}M",
        "토막",
        sum((len(p.n) for p in D)),
        "글자",
        sum((len(p.ids) for p in D)),
    )
    done = f"models/v3-{a.name}.pt"
    state = done[:-3] + ".state"
    opt = torch.optim.AdamW(net.parameters(), lr=a.lr, betas=(0.9, 0.98), weight_decay=0.01, fused=True)
    sc = torch.amp.GradScaler("cuda", init_scale=4096)
    ema = {k: v.detach().clone() for k, v in net.state_dict().items()}
    step = 0
    spent = 0.0
    if os.path.exists(state) and (not a.bench):
        z = torch.load(state, map_location=dev)
        net.load_state_dict(z["net"])
        ema = z["ema"]
        opt.load_state_dict(z["opt"])
        sc.load_state_dict(z["sc"])
        step, spent = (z["step"], z["spent"])
        say("이어서", step)
        del z
    stop = threading.Event()
    q = ahead(stream(D, a.chars, step + 31), stop)
    t0 = time.time()
    saved = t0
    s0 = step
    acc = torch.zeros(6, device=dev)
    k0 = 0
    net.train()
    while True:
        u = (spent + time.time() - t0) / (a.minutes * 60)
        if u >= 1 or (a.bench and step >= a.bench):
            break
        ids, y, ts, ta = q.get()
        ids = ids.long()
        y = y.long()
        for g in opt.param_groups:
            g["lr"] = a.lr * min(1, (step + 1) / 800) * (0.02 + 0.98 * 0.5 * (1 + math.cos(math.pi * u)))
        with torch.no_grad():
            p = torch.sigmoid(ts.float() * 16 / 255 - 8)
            ta = ta.float() / 255
            ta = torch.cat([(1 - ta.sum(-1, keepdim=True)).clamp(0, 1), ta], -1)
            x = noise(ids, y, 0.35)
            m = lx.match(x)
            m = m * (torch.rand(m.shape, device=dev) > 0.08)
            keep = (torch.rand(len(x), device=dev) > 0.06).float()
            us = (
                (y & 1 > 0) & (torch.rand(len(x), 1, device=dev) < 0.2) & (torch.rand(x.shape, device=dev) < 0.4)
            ).long()
        with half():
            o = net(x, m, us, keep)
        o = o.float()
        hard = (y & 1).float()
        off = (p - hard).abs() > 0.92
        y2 = torch.where(off, y | 2, y)
        ls = losses(o, y2, ids)
        pos = (ids > 0).float()
        pos[:, 0] = 0
        kd = (F.binary_cross_entropy_with_logits(o[..., 0], p, reduction="none") * pos).sum() / pos.sum()
        ka = (
            F.cross_entropy(o[..., 1:4].transpose(1, 2), ta.transpose(1, 2), reduction="none") * pos
        ).sum() / pos.sum()
        L = 0.3 * ls[0] + 0.7 * kd + 0.25 * ka + 0.1 * ls[2] + 0.1 * ls[3] + 0.2 * ls[4] + 0.1 * ls[5]
        opt.zero_grad(set_to_none=True)
        sc.scale(L).backward()
        sc.unscale_(opt)
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        sc.step(opt)
        sc.update()
        step += 1
        if step % 10 == 0:
            dc = min(0.999, step / (step + 200.0)) ** 10
            with torch.no_grad():
                for k, v in net.state_dict().items():
                    ema[k].lerp_(v, 1 - dc) if v.is_floating_point() else ema[k].copy_(v)
        if step % 20 == 0:
            acc += torch.stack(
                [L.detach(), kd.detach(), ka.detach(), ls[0].detach(), ls[4].detach(), off.float().mean()]
            )
            k0 += 1
        if step % (100 if a.bench else 1000) == 0:
            v = (acc / k0).tolist()
            say(
                a.name,
                step,
                f"{(step - s0) / (time.time() - t0):.1f}회/초",
                f"{100 * u:.0f}%",
                " ".join((f"{x:.4f}" for x in v)),
                "배율",
                int(sc.get_scale()),
                f"최대 {torch.cuda.max_memory_allocated() / 2 ** 30:.1f}GB",
            )
            acc.zero_()
            k0 = 0
            if not all((math.isfinite(x) for x in v)):
                raise SystemExit("발산")
            if not a.bench and time.time() - saved > 240:
                saved = time.time()
                torch.save(
                    dict(
                        net=net.state_dict(),
                        ema=ema,
                        opt=opt.state_dict(),
                        sc=sc.state_dict(),
                        step=step,
                        spent=spent + saved - t0,
                        model=ema,
                        cfg=net.cfg,
                    ),
                    state + ".tmp",
                )
                os.replace(state + ".tmp", state)
    stop.set()
    q.maker.join()
    if not a.bench:
        torch.save(dict(model=ema, cfg=net.cfg, step=step), done)
        say("SMALL_DONE", a.name, step)
