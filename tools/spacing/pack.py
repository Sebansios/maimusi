"""라벨을 붙인 문장을 자료별로 한 배열에 이어 붙인다. 램이 작은 기기에서 파일을 바로 읽어 쓰려고 만든다."""

import glob, os, numpy as np
from common import WORK

os.chdir(WORK)
os.makedirs("data/pack", exist_ok=True)
S = dict(
    dict=("data/lab/small_dict_*", 0),
    fw=("data/lab/fw_*", 6000000),
    kornli=("data/lab/small_kornli_*", 0),
    klue=("data/lab/small_klue_*", 0),
    aya=("data/lab/small_aya_*", 0),
    massive=("data/lab/small_massive_*", 0),
    nsmc=("data/lab/small_nsmc_*", 0),
    kmhas=("data/lab/small_kmhas_*", 0),
    slang=("data/lab_slang/fw_*", 0),
    slangd=("data/lab_slang/small_dict*", 0),
    nikl=("data/nikl/small_*", 0),
    slangn=("data/lab_slang/small_nikl*", 0),
    comm=("data/lab/comm_*", 0),
    kc=("data/lab/cmt_kc_*", 0),
    dc=("data/lab/cmt_dc*", 0),
)
r = np.random.default_rng(5)
for k, (g, cap) in S.items():
    F = sorted(glob.glob(g + ".npz"))
    r.shuffle(F)
    I = []
    Y = []
    N = []
    c = 0
    for f in F:
        z = np.load(f)
        I.append(z["ids"].astype(np.uint16))
        Y.append(z["y"].astype(np.uint16))
        N.append(z["n"].astype(np.int32))
        c += len(z["n"])
        if cap and c >= cap:
            break
    for a, b in (("ids", I), ("y", Y), ("n", N)):
        np.save(f"data/pack/{k}.{a}.npy", np.concatenate(b))
    print(k, c, sum(len(x) for x in I), flush=True)
I = []
H = []
N = []
for f in (
    sorted(glob.glob("data/noisy/cmt_dc*.npz"))
    + sorted(glob.glob("data/noisy/comm_*.npz"))
    + sorted(glob.glob("data/noisy/cmt_kc*.npz"))
):
    z = np.load(f)
    I.append(z["ids"].astype(np.uint16))
    H.append(z["h"].astype(np.uint8))
    N.append(z["n"].astype(np.int32))
for a, b in (("ids", I), ("h", H), ("n", N)):
    np.save(f"data/pack/noisy.{a}.npy", np.concatenate(b))
