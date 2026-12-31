"""맞춤법이 틀린 글 만들기. 띄어쓰기 정답은 그대로 두고 글자만 바꾼다.

noise(): 학습 중에 음절의 첫소리·가운뎃소리·끝소리를 바꾼다(머거써, 조아, 해써용, 그럼 안 대).
slang(): 길이가 바뀌는 줄임말·소리 나는 대로 적은 말(어떻게→어케)을 미리 만들어 둔다."""

import os, glob, random
import numpy as np, torch

from common import *

CO = {
    1: (0, 0),
    2: (0, 1),
    3: (1, 9),
    4: (0, 2),
    5: (4, 12),
    6: (0, 2),
    7: (0, 3),
    8: (0, 5),
    9: (8, 0),
    10: (8, 6),
    11: (8, 7),
    12: (8, 9),
    13: (8, 16),
    14: (8, 17),
    15: (0, 5),
    16: (0, 6),
    17: (0, 7),
    18: (0, 10),
    19: (0, 9),
    20: (0, 10),
    22: (0, 12),
    23: (0, 14),
    24: (0, 15),
    25: (0, 16),
    26: (0, 17),
    27: (0, 11),
}
CS = {
    20: (19, 19, 0),
    6: (4, 4),
    15: (8, 8),
    2: (1, 1),
    18: (17, 17),
    27: (0, 19),
    5: (4, 4),
    9: (1, 8),
    11: (8, 17),
    10: (16, 16),
    26: (17, 17),
    25: (19, 19),
    22: (19, 19),
    23: (19, 19),
    19: (20, 0),
    7: (19, 0),
    3: (1, 1),
    13: (8, 8),
    4: (0, 4),
    1: (1, 0),
    21: (0, 21),
}
VC = {
    1: (5, 5),
    5: (1, 1),
    3: (7, 7),
    7: (5, 3),
    10: (11, 15),
    11: (10, 1),
    15: (10, 11),
    19: (18, 20),
    14: (4, 8),
    9: (0, 0),
    16: (20, 20),
    13: (18, 17),
    18: (13, 4),
}
VK = {
    0: (2, 4),
    4: (6, 13),
    8: (13, 12),
    13: (17, 14),
    12: (17, 6),
    6: (4, 4),
    18: (13, 13),
    1: (3, 2),
    5: (7, 1),
    20: (16, 18),
    2: (0, 0),
}
OT = {
    0: (1, 1),
    3: (4, 4),
    7: (8, 8),
    9: (10, 10),
    12: (13, 14),
    1: (0, 0),
    4: (3, 3),
    8: (7, 7),
    10: (9, 9),
    13: (12, 12),
    14: (12, 13),
    15: (0, 1),
    16: (3, 4),
    17: (7, 8),
    18: (11, 11),
    2: (5, 5),
}


def tab(m, n):
    t = torch.arange(n)[:, None].repeat(1, 2)
    for k, v in m.items():
        t[k] = torch.tensor((v * 2)[:2] if len(v) == 1 else v[:2])
    return t


_T = {}


def noise(ids, y, share=0.35):
    dev = ids.device
    if dev not in _T:
        _T[dev] = [
            tab(VC, 21).to(dev),
            tab(VK, 21).to(dev),
            tab(CS, 28).to(dev),
            tab(OT, 19).to(dev),
            torch.tensor([CO.get(i, (i, -1)) for i in range(28)], device=dev),
        ]
    vc, vk, cs, ot, co = _T[dev]
    B, T = ids.shape
    R = lambda *z: torch.rand(*z, device=dev)
    syl = (ids >= 1) & (ids <= 11172)
    s = (ids - 1).clamp(0, 11171)
    o = s // 588
    v = s % 588 // 28
    c = s % 28
    nx = torch.nn.functional.pad(syl, (0, 1))[:, 1:] & (torch.nn.functional.pad(y & 1, (0, 1))[:, 1:] == 0)
    end = ~nx
    on = (R(B, 1) < share) & syl
    q = 0.03 + 0.75 * R(B, 1) ** 2

    def hit(p, k):
        return on & (R(B, 1) < p) & (R(B, T) < q * k)

    def alt(t, x):
        return t[x].gather(-1, (R(B, T, 1) < 0.5).long())[..., 0]

    # 소리 나는 대로: 받침이 다음 글자 첫소리로 넘어간다
    no = torch.nn.functional.pad(o, (0, 1))[:, 1:]
    l = hit(0.55, 1.3) & nx & (no == 11) & (c > 0) & (co[c][..., 1] >= 0)
    lp = torch.nn.functional.pad(l, (1, 0))[:, :T]
    on2 = torch.nn.functional.pad(co[c][..., 1], (1, 0))[:, :T]
    c = torch.where(l, co[c][..., 0], c)
    o = torch.where(lp, on2.clamp(min=0), o)
    v = torch.where(hit(0.5, 0.5), alt(vc, v), v)
    v = torch.where(hit(0.35, 0.4), alt(vk, v), v)
    c = torch.where(hit(0.5, 0.8), alt(cs, c), c)
    o = torch.where(hit(0.35, 0.35), alt(ot, o), o)
    # 말끝 꾸밈: 했어용, 반가웡, 갈게욤
    z = torch.tensor([21, 16, 4, 21, 19, 21], device=dev)[(R(B, T) * 6).long()]
    c = torch.where(hit(0.3, 0.6) & end & (c == 0), z, c)
    yo = (o == 11) & (v == 12) & end & hit(0.4, 1.5)
    v = torch.where(yo, torch.tensor([6, 17, 6, 12], device=dev)[(R(B, T) * 4).long()], v)
    # 손이 미끄러진 글자
    v = torch.where(hit(0.25, 0.12), (R(B, T) * 21).long(), v)
    o = torch.where(hit(0.25, 0.12), (R(B, T) * 19).long(), o)
    c = torch.where(hit(0.25, 0.12), (R(B, T) * 28).long(), c)
    return torch.where(syl, o * 588 + v * 28 + c + 1, ids)


# 길이가 바뀌는 말. 어절 안에서만 바꾼다.
P = [
    ("어떻게", "어케 어떠케 어뜨케 어캐 어뜩해 우째 어찌"),
    ("어떡해", "어뜨캐 어떠케 어카지 어뜩해"),
    ("그냥", "걍 기냥 구냥 그낭"),
    ("무엇", "머 모 뭣"),
    ("뭐", "머 모 뭥 뭐어"),
    ("조금", "쫌 쪼끔 쪼금 쪼꼼 좀"),
    ("너무", "넘 넘넘 너모 너무너무 느무 넘무"),
    ("그런데", "근데 그른데 근뎅"),
    ("그러니까", "그니까 그니깐 긍까 그까"),
    ("아니야", "아냐 아니양 아닌데 아님"),
    ("진짜", "ㄹㅇ 진쨔 찐짜 진챠 ㅈㅉ"),
    ("정말", "증말 정마알 정말루"),
    ("인정", "ㅇㅈ"),
    ("맛있", "마싯 마싰 맛잇 마시"),
    ("재미있", "재밌 잼있 재밋 재미잇"),
    ("괜찮", "갠찮 괜찬 갠춘 괜춘 갠찬"),
    ("귀여", "커여 기여 긔여 규ㅕ"),
    ("귀엽", "기엽 커엽 귀욥"),
    ("같아", "가태 같애 가타 같으 갓아"),
    ("같은", "가튼 같흔 가은"),
    ("하세요", "하세여 하셈 하삼 하세욤 하세용"),
    ("해요", "해여 해용 해욤 햄"),
    ("했어", "햇어 해써 했엉 햇엉"),
    ("있어", "이써 잇어 있엉 이쪄"),
    ("없어", "업서 없엉 업어 엄써"),
    ("습니다", "슴다 슴니다 읍니다 습니당 슴당 습미다"),
    ("합니다", "함다 합니당 함니다 함미다"),
    ("입니다", "임다 입니당 임니다 임미다"),
    ("네요", "네여 네욤 네용 넹"),
    ("거든요", "거등요 거든여 거덩"),
    ("잖아", "자나 잔아 잖슴 잖앙"),
    ("싶어", "시퍼 십어 싶엉 싶따"),
    ("싶다", "십다 시푸다 싶당 시프다"),
    ("않", "안 않느"),
    ("안 되", "안 돼"),
    ("되", "돼 대"),
    ("돼", "되 대 됑"),
    ("됐", "됬 댔 됏"),
    ("할게", "할께 하께 할겡"),
    ("을게", "을께 으께"),
    ("거야", "꺼야 고야 거얌 구야"),
    ("거예요", "거에요 꺼에요 거에여 거예여 거얘요"),
    ("이에요", "이예요 이에여 이예여"),
    ("예요", "에요 에여 예여"),
    ("봐", "바 봐바"),
    ("이거", "요거 이고 이그 이것"),
    ("그거", "고거 그고"),
    ("저거", "저고 조거"),
    ("나도", "나두 나동"),
    ("하고", "하구 하궁"),
    ("그리고", "글고 그리구 글구"),
    ("그래서", "그래성 구래서 글애서"),
    ("그래", "구래 그랭 글애 구랭"),
    ("아니", "아뉘 아닝 안이"),
    ("안녕", "안뇽 안녕 아녕 안농"),
    ("친구", "칭구 친규 칭긔"),
    ("오늘", "오늘 오눌 오느르"),
    ("내일", "낼 냴 내일"),
    ("다음", "담 다움"),
    ("마음", "맘 마움"),
    ("처음", "첨 처움"),
    ("재미", "잼 재미"),
    ("사람", "사람 사람 살암"),
    ("선생님", "쌤 샘 선생님 슨상님"),
    ("때문", "땜 때무네 때문"),
    ("이제", "인제 이쟈 인쟈"),
    ("완전", "완죤 완저니 왼전"),
    ("엄청", "엄청 음청 엄충"),
    ("대박", "대애박 대빡 대박"),
    ("미안", "먄 미얀 미앙"),
    ("고마워", "고마웡 고마어 고마버"),
    ("감사", "감솨 캄사 감사"),
    ("축하", "추카 축카"),
    ("사랑", "싸랑 사룽 샤랑"),
    ("보고", "보구 보고"),
    ("아이고", "에고 아이구 애고"),
    ("무슨", "뭔 먼 무신"),
    ("왜", "외 왜애 웨"),
    ("제가", "제까 재가 쟤가"),
    ("내가", "네가 내까 니가"),
    ("빨리", "빨랑 빨리 빠리"),
    ("오랜만", "오랫만 올만 오랜만"),
    ("금세", "금새"),
    ("며칠", "몇일"),
    ("웬일", "왠일"),
    ("도대체", "도데체 도대채"),
    ("역시", "역쉬 엮시"),
    ("어제", "어재 어쟤 으제"),
    ("근데", "긍데 근뎁 그데"),
    ("밥", "밥 빱"),
    ("ㅋㅋ", "ㅋㅋㅋㅋ ㅋ 크크 ㅋㄷㅋㄷ 켘"),
    ("ㅎㅎ", "ㅎ 헤헤 흐흐 ㅎㅎㅎㅎ"),
]
PP = [(a, [x for x in b.split() if " " not in x]) for a, b in P if " " not in a]
FIRST = {}
for a, b in PP:
    FIRST.setdefault(a[0], []).append((a, b))
for k in FIRST:
    FIRST[k].sort(key=lambda z: -len(z[0]))
INV = np.empty(VOCAB + 1, dtype="U1")
INV[:] = "\x01"
for i in range(11172):
    INV[i + 1] = chr(0xAC00 + i)
for i in range(51):
    INV[JAMO0 + i] = chr(0x3131 + i)


def slang(job):
    f, frac, out = job
    z = np.load(f)
    r = random.Random(f)
    ids, y, n = z["ids"], z["y"], z["n"]
    st = np.concatenate([[0], np.cumsum(n)[:-1]])
    I = []
    Y = []
    N = []
    for a, L in zip(st, n):
        if r.random() > frac:
            continue
        s = "".join(INV[ids[a : a + L]].tolist())
        yy = y[a : a + L]
        oi = []
        oy = []
        i = 0
        ch = 0
        rate = r.choice((0.35, 0.7, 1.0))
        while i < L:
            for w, b in FIRST.get(s[i], ()):
                if s.startswith(w, i) and not (yy[i + 1 : i + len(w)] & 3).any() and r.random() < rate:
                    x = encode(r.choice(b))
                    k = np.minimum(np.arange(len(x)), len(w) - 1)
                    t = yy[i : i + len(w)][k].copy()
                    t[1:] &= ~np.uint16(63)
                    oi.append(x)
                    oy.append(t)
                    i += len(w)
                    ch += 1
                    break
            else:
                # 끝소리 늘이기: 진짜아아
                oi.append(ids[a + i : a + i + 1])
                oy.append(yy[i : i + 1])
                g = ids[a + i]
                if (
                    ch
                    and 1 <= g <= 11172
                    and (g - 1) % 28 == 0
                    and (i + 1 == L or yy[i + 1] & 1)
                    and r.random() < 0.05
                ):
                    k = r.randint(1, 3)
                    oi.append(np.full(k, 11 * 588 + (g - 1) % 588 // 28 * 28 + 1, ids.dtype))
                    oy.append(np.full(k, yy[i] & ~np.uint16(127), yy.dtype))
                i += 1
        if ch:
            x = np.concatenate(oi)
            I.append(x)
            Y.append(np.concatenate(oy))
            N.append(len(x))
    if N:
        np.savez(
            f"data/lab_slang/{out}.npz",
            ids=np.concatenate(I).astype(ids.dtype),
            y=np.concatenate(Y).astype(y.dtype),
            n=np.array(N, np.int32),
        )
    return len(N)


if __name__ == "__main__":
    import multiprocessing as mp

    os.chdir(WORK)
    os.makedirs("data/lab_slang", exist_ok=True)
    J = (
        [(f, 0.5, os.path.basename(f)[:-4]) for f in sorted(glob.glob("data/lab/fw_*.npz"))[::4]]
        + [(f, 0.6, os.path.basename(f)[:-4]) for f in glob.glob("data/lab/small_dict*.npz")]
        + [(f, 0.35, os.path.basename(f)[:-4]) for f in glob.glob("data/nikl/small_*.npz")]
    )
    with mp.Pool(6) as p:
        print("SLANG_DONE", sum(p.imap_unordered(slang, J)), flush=True)
