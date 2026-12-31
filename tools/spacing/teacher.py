"""댓글로 미리 학습된 KcELECTRA(MIT)를 글자 단위 띄어쓰기 선생으로 바꿔 학습한다. 멈추면 이어서 한다."""

import argparse
import torch.nn as nn
from feed import *
from network import Lexicon, lexfeat, losses, NC, NT
from noise import noise


class Layer(nn.Module):

    def __init__(s, d=768, h=12, f=3072, p=0.1):
        super().__init__()
        s.h = h
        s.q = nn.Linear(d, d)
        s.k = nn.Linear(d, d)
        s.v = nn.Linear(d, d)
        s.o = nn.Linear(d, d)
        s.n1 = nn.LayerNorm(d, eps=1e-12)
        s.f1 = nn.Linear(d, f)
        s.f2 = nn.Linear(f, d)
        s.n2 = nn.LayerNorm(d, eps=1e-12)
        s.dp = nn.Dropout(p)
        s.p = p

    def forward(s, x, mask):
        B, T, D = x.shape
        q, k, v = (f(x).view(B, T, s.h, D // s.h).transpose(1, 2) for f in (s.q, s.k, s.v))
        a = F.scaled_dot_product_attention(q, k, v, attn_mask=mask, dropout_p=s.p if s.training else 0.0)
        x = s.n1(x + s.dp(s.o(a.transpose(1, 2).reshape(B, T, D))))
        return s.n2(x + s.dp(s.f2(F.gelu(s.f1(x)))))


class Big(nn.Module):
    """글자 임베딩에 사전 정보를 더해 트랜스포머에 넣고, 끝에 양방향 LSTM 한 층을 둔다."""

    def __init__(s, layers=12):
        super().__init__()
        s.cfg = dict(kind="big", layers=layers)
        s.ch = nn.Embedding(VOCAB + 1, 768)
        s.pos = nn.Embedding(512, 768)
        s.typ = nn.Parameter(torch.zeros(768))
        s.cls = nn.Parameter(torch.zeros(768))
        s.n = nn.LayerNorm(768, eps=1e-12)
        s.dp = nn.Dropout(0.1)
        s.L = nn.ModuleList((Layer() for _ in range(layers)))
        s.lx = nn.Linear(4 * NC, 96)
        s.ls = nn.Embedding(MAXL + 1, 16)
        s.le = nn.Embedding(MAXL + 1, 16)
        s.us = nn.Embedding(2, 16)
        s.up = nn.Linear(144, 768)
        nn.init.zeros_(s.up.weight)
        nn.init.zeros_(s.up.bias)
        s.dn = nn.Linear(768, 256)
        s.rnn = nn.LSTM(256 + 144, 256, 1, batch_first=True, bidirectional=True)
        s.out = nn.Linear(512, 1 + 3 + 1 + 1 + NT + 1)

    def forward(s, ids, m, us, keep=None):
        b, ls, le = lexfeat(m)
        if keep is not None:
            b = b * keep[:, None, None]
            ls = ls * keep[:, None].long()
            le = le * keep[:, None].long()
        z = torch.cat([s.lx(b), s.ls(ls), s.le(le), s.us(us)], -1)
        B, T = ids.shape
        x = s.ch(ids) + s.up(z)
        x = torch.cat([s.cls.expand(B, 1, -1), x], 1)
        x = s.dp(s.n(x + s.pos.weight[None, : T + 1] + s.typ))
        ok = F.pad(ids > 0, (1, 0), value=True)[:, None, None]
        for l in s.L:
            x = l(x, ok)
        x = torch.cat([F.gelu(s.dn(x[:, 1:])), z], -1) * (ids > 0)[..., None]
        n = (ids > 0).sum(1).cpu()
        x, _ = s.rnn(nn.utils.rnn.pack_padded_sequence(x, n, batch_first=True, enforce_sorted=False))
        x, _ = nn.utils.rnn.pad_packed_sequence(x, batch_first=True, total_length=T)
        return s.out(s.dp(x))

    def load_pre(s, path):
        # v2023: 바이트 BPE. 음절이 한 토큰인 것만 가져온다. v2022: vocab.txt
        if os.path.exists(path + "/tokenizer.json"):
            from safetensors.torch import load_file

            W = load_file(path + "/model.safetensors")
            v = json.load(open(path + "/tokenizer.json", encoding="utf-8"))["model"]["vocab"]
            bs = [*range(33, 127), *range(161, 173), *range(174, 256)]
            cs = bs + [256 + i for i in range(256 - len(bs))]
            bs += [b for b in range(256) if b not in bs]
            E = {chr(c): b for b, c in zip(bs, cs)}
            V = {}
            for t, i in v.items():
                if t in ("[UNK]", "[CLS]"):
                    V[t] = i
                    continue
                try:
                    w = bytes((E[c] for c in t)).decode()
                except (UnicodeDecodeError, KeyError):
                    continue
                V.setdefault(w[1:] if w[:1] == " " and len(w) > 1 else "##" + w, i)
        else:
            W = torch.load(path + "/pytorch_model.bin", map_location="cpu", weights_only=True)
            V = {t.rstrip("\n"): i for i, t in enumerate(open(path + "/vocab.txt", encoding="utf-8"))}
        e = W["electra.embeddings.word_embeddings.weight"]
        miss = 0

        def mean(*w):
            i = [V[x] for x in w if x in V]
            return e[i].mean(0) if i else None

        M = torch.empty(VOCAB + 1, 768)
        M[0] = 0
        unk = e[V["[UNK]"]]
        for i in range(1, VOCAB + 1):
            if i < 11173:
                c = chr(44032 + i - 1)
                r = mean(c, "##" + c)
            elif i < LAT0:
                c = chr(12593 + i - JAMO0)
                r = mean(c, "##" + c)
            elif i < DIG:
                c = chr(97 + i - LAT0)
                r = mean(c, "##" + c)
            elif i == DIG:
                r = mean(*"0123456789", *("##" + str(k) for k in range(10)))
            elif i == END:
                r = mean(".", "?", "!", ",")
            elif i == SYM:
                r = mean("-", "/", "~", "(", ")", ":", '"')
            else:
                r = None
            if r is None:
                r = unk
                miss += 1
            M[i] = r
        # 없는 음절은 첫·가운뎃·끝소리로 짐작한 값에서 시작한다
        have = [i for i in range(1, 11173) if any((w in V for w in (chr(44032 + i - 1), "##" + chr(44032 + i - 1))))]
        I = torch.tensor(range(11172))
        X = torch.zeros(11172, 19 + 21 + 28 + 1)
        X[I, I // 588] = 1
        X[I, 19 + I % 588 // 28] = 1
        X[I, 40 + I % 28] = 1
        X[:, 68] = 1
        h = torch.tensor(have) - 1
        G = X[h].double()
        R = torch.linalg.solve(G.T @ G + 2 * torch.eye(69).double(), G.T @ M[h + 1].double()).float()
        lack = torch.ones(11172, dtype=torch.bool)
        lack[h] = False
        M[1:11173][lack] = (X @ R)[lack]
        s.ch.weight.data.copy_(M)
        g = lambda k: W["electra.embeddings." + k]
        s.pos.weight.data.copy_(g("position_embeddings.weight"))
        s.typ.data.copy_(g("token_type_embeddings.weight")[0])
        s.cls.data.copy_(e[V["[CLS]"]])
        s.n.weight.data.copy_(g("LayerNorm.weight"))
        s.n.bias.data.copy_(g("LayerNorm.bias"))
        for i, l in enumerate(s.L):
            q = f"electra.encoder.layer.{i}."
            for a, k in (
                (l.q, "attention.self.query"),
                (l.k, "attention.self.key"),
                (l.v, "attention.self.value"),
                (l.o, "attention.output.dense"),
                (l.n1, "attention.output.LayerNorm"),
                (l.f1, "intermediate.dense"),
                (l.f2, "output.dense"),
                (l.n2, "output.LayerNorm"),
            ):
                a.weight.data.copy_(W[q + k + ".weight"])
                a.bias.data.copy_(W[q + k + ".bias"])
        return miss


def data():
    W = dict(
        dict=0.15,
        fw=0.3,
        kornli=0.03,
        klue=0.05,
        aya=0.005,
        massive=0.02,
        nsmc=0.03,
        kmhas=0.02,
        comm=0.12,
        kc=0.12,
        dc=0.02,
        slang=0.09,
        slangd=0.03,
    )
    return [(Source(k), w) for k, w in W.items()]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    A = ap.add_argument
    A("--minutes", type=float, default=150)
    A("--bench", type=int, default=0)
    A("--chars", type=int, default=4500)
    A("--lr", type=float, default=6e-05)
    A("--acc", type=int, default=3)
    A("--pre", default="pre/kcelectra")
    a = ap.parse_args()
    lx = Lexicon(json.load(open("data/lexicon.json", encoding="utf-8")), dev)
    net = Big().to(dev)
    done = "models/v3-teacher.pt"
    state = done[:-3] + ".state"
    say("새로 넣은 글자", net.load_pre(a.pre), f"{sum((p.numel() for p in net.parameters())) / 1000000.0:.1f}M")
    D = data()
    say("자료", sum((p.n for p, _ in D)))
    old = [p for n, p in net.named_parameters() if n.split(".")[0] in ("ch", "pos", "typ", "cls", "n", "L")]
    new = [p for n, p in net.named_parameters() if n.split(".")[0] not in ("ch", "pos", "typ", "cls", "n", "L")]
    opt = torch.optim.AdamW(
        [dict(params=old, lr=a.lr, k=a.lr), dict(params=new, lr=0.001, k=0.001)],
        betas=(0.9, 0.98),
        weight_decay=0.01,
        fused=True,
    )
    sc = torch.amp.GradScaler("cuda", init_scale=1024)
    step = 0
    spent = 0.0
    if os.path.exists(state) and (not a.bench):
        z = torch.load(state, map_location=dev)
        net.load_state_dict(z["net"])
        opt.load_state_dict(z["opt"])
        sc.load_state_dict(z["sc"])
        step, spent = (z["step"], z["spent"])
        say("이어서", step, f"{spent / 60:.0f}분째")
        del z
    stop = threading.Event()
    q = feed(D, a.chars, step + 101, stop)
    net.train()
    t0 = time.time()
    saved = t0
    acc = torch.zeros(6, device=dev)
    k0 = 0
    s0 = step
    seen = 0
    while True:
        u = (spent + time.time() - t0) / (a.minutes * 60)
        if u >= 1 or (a.bench and step >= a.bench):
            break
        f = min(1, (step + 1) / 500) * (0.03 + 0.97 * 0.5 * (1 + math.cos(math.pi * u)))
        for g in opt.param_groups:
            g["lr"] = g["k"] * f
        for _ in range(a.acc):
            ids, y = q.get()
            seen += ids.numel()
            with torch.no_grad():
                ids = noise(ids, y, 0.35)
                m = lx.match(ids)
                m = m * (torch.rand(m.shape, device=dev) > 0.08)
                keep = (torch.rand(len(ids), device=dev) > 0.06).float()
                us = (
                    (y & 1 > 0)
                    & (torch.rand(len(ids), 1, device=dev) < 0.2)
                    & (torch.rand(ids.shape, device=dev) < 0.4)
                ).long()
            with half():
                o = net(ids, m, us, keep)
            ls = losses(o.float(), y, ids)
            L = (ls[0] + 0.25 * ls[1] + 0.1 * ls[2] + 0.1 * ls[3] + 0.15 * ls[4] + 0.05 * ls[5]) / a.acc
            sc.scale(L).backward()
        sc.unscale_(opt)
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        sc.step(opt)
        sc.update()
        opt.zero_grad(set_to_none=True)
        step += 1
        acc += torch.stack([x.detach() for x in ls])
        k0 += 1
        if step % (20 if a.bench else 250) == 0:
            v = (acc / k0).tolist()
            say(
                "teacher",
                step,
                f"{(step - s0) / (time.time() - t0):.2f}회/초 {seen / (time.time() - t0) / 1000:.1f}천 글자/초",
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
            if not a.bench and time.time() - saved > 600:
                saved = time.time()
                torch.save(
                    dict(
                        net=net.state_dict(),
                        opt=opt.state_dict(),
                        sc=sc.state_dict(),
                        step=step,
                        spent=spent + saved - t0,
                        cfg=net.cfg,
                        model=net.state_dict(),
                    ),
                    state + ".tmp",
                )
                os.replace(state + ".tmp", state)
    stop.set()
    q.maker.join()
    if not a.bench:
        torch.save(
            dict(
                model={k: v.half() if v.is_floating_point() else v for k, v in net.state_dict().items()},
                cfg=net.cfg,
                step=step,
            ),
            done,
        )
        say("BIG_DONE", step)
