"""학습 스크립트가 함께 쓰는 것: data/pack의 자료를 바로 읽어 묶음으로 내준다. GPU 한 장(6GB)과 적은 램으로 충분하다."""

import os, json, time, math, threading, queue, ctypes
import numpy as np, torch, torch.nn.functional as F

from common import *

os.chdir(WORK)
dev = "cuda"
say = lambda *x: print(time.strftime("%H:%M:%S"), *x, flush=True)
if os.name == "nt":
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000)  # 보통보다 낮은 우선순위
    threading.Thread(
        target=lambda: [(k.SetThreadExecutionState(0x80000001), time.sleep(30)) for _ in iter(int, 1)], daemon=True
    ).start()
torch.cuda.set_per_process_memory_fraction(0.8)
torch.manual_seed(7)
torch.set_num_threads(4)


class Source:
    def __init__(s, name, path="data/pack"):
        s.ids = np.load(f"{path}/{name}.ids.npy", mmap_mode="r")
        s.y = np.load(f"{path}/{name}.y.npy", mmap_mode="r")
        n = np.load(f"{path}/{name}.n.npy")
        st = np.concatenate([[0], np.cumsum(n, dtype=np.int64)[:-1]])
        cut = np.empty(len(s.y), bool)
        for i in range(0, len(cut), 1 << 24):
            cut[i : i + (1 << 24)] = (s.y[i : i + (1 << 24)] & 1) > 0
        cut[st] = True
        b = np.flatnonzero(cut)
        s.fb = np.searchsorted(b, st).astype(np.uint32)
        s.b = np.append(b, len(cut)).astype(np.uint32)
        s.n = len(n)

    def pick(s, r, m):
        i = (r.random(m) * s.n).astype(np.int64)
        f = s.fb[i].astype(np.int64)
        l = np.where(i + 1 < s.n, s.fb[np.minimum(i + 1, s.n - 1)], len(s.b) - 1).astype(np.int64)
        nb = l - f
        full = r.random(m) < 0.45
        k = np.minimum(nb, 1 + r.geometric(0.16, m))
        k = np.where(full, nb, k)
        q = (r.random(m) * (nb - k + 1)).astype(np.int64)
        q = np.where(full, 0, q)
        return s.b[f + q].astype(np.int64), s.b[f + q + k].astype(np.int64)


def batches(parts, chars, seed):
    """parts=[(Source, 몫)]. 어절 단위로 임의로 자른 토막을 길이순으로 묶는다."""
    r = np.random.default_rng(seed)
    w = np.array([x for _, x in parts], float)
    w /= w.sum()
    N = 40960
    while True:
        c = r.multinomial(N, w)
        S = np.repeat(np.arange(len(parts)), c)
        se = [p.pick(r, m) for (p, _), m in zip(parts, c) if m]
        st = np.concatenate([x[0] for x in se])
        L = np.concatenate([x[1] for x in se]) - st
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
            ids = np.zeros((len(q), T), np.int32)
            y = np.zeros((len(q), T), np.int32)
            g = np.arange(T)[None]
            for k in np.unique(S[q]):
                h = np.flatnonzero(S[q] == k)
                p = parts[k][0]
                ok = g < L[q[h]][:, None]
                ix = np.minimum(st[q[h]][:, None] + g, len(p.ids) - 1)
                ids[h] = p.ids[ix] * ok
                y[h] = p.y[ix] * ok
            ids = torch.from_numpy(ids).pin_memory().to(dev, non_blocking=True).long()
            y = torch.from_numpy(y).pin_memory().to(dev, non_blocking=True).long()
            l = torch.from_numpy(L[q]).to(dev)[:, None]
            g = torch.arange(T, device=dev)[None]
            # 문장부호를 빼고 치는 경우: 끝의 것만 또는 모두
            u = torch.rand(len(q), 1, device=dev)
            pun = ids == END
            keep = (ids > 0) & ~(pun & ((u < 0.25) | ((u < 0.6) & (g >= l - 3))))
            od = torch.argsort((~keep).to(torch.uint8), dim=1, stable=True)
            ids = torch.gather(ids * keep, 1, od)
            y = torch.gather(y * keep, 1, od)
            good = (ids > 0).sum(1) >= 1
            ids = ids[good]
            y = y[good]
            if len(ids):
                T = int((ids > 0).sum(1).max())
                yield ids[:, :T], y[:, :T]


def ahead(it, stop):
    """묶음을 다른 스레드에서 미리 만들어 둔다. stop을 켜면 끝난다."""
    q = queue.Queue(8)

    def go():
        while not stop.is_set():
            x = next(it)
            while not stop.is_set():
                try:
                    q.put(x, timeout=1)
                    break
                except queue.Full:
                    pass

    q.maker = threading.Thread(target=go, daemon=True)
    q.maker.start()
    return q


def feed(parts, chars, seed, stop):
    return ahead(batches(parts, chars, seed), stop)


half = lambda: torch.autocast(dev, torch.float16)
