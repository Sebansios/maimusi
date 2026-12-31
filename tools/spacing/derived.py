"""표준국어대사전·우리말샘의 붙임표에서 규칙이 읽을 용언 두 가지를 모은다(한글 맞춤법 제47항).

derived_verbs.json: 활용형이 세 글자 이상인 합성·파생 용언. 뒤의 보조 용언을 붙이지 않는다(떠내려가 버렸다).
whole_verbs.json: 본용언과 보조 용언처럼 보이지만 한 낱말인 것. 설정과 상관없이 붙인다(물어보다, 도와주다)."""

import os, glob, json, re, multiprocessing as mp
from collections import defaultdict

from common import *
from dictionaries import dic

AUXILIARY = re.compile(r"([가-힣]{2,})-(?:보|주|드리|가|오|내|놓|두|버리)다")
# 띄어 쓴 말로도 자주 읽혀 모델에 맡긴다: 들어 주세요, 눌러 보세요, 오래 가지고
AMBIGUOUS = set(
    "들어주다 보아주다 죽여주다 밀어주다 몰아주다 갈아주다 접어주다 찔러주다 그어주다 끝내주다 훔쳐주다 홈쳐주다 흘려주다 "
    "눌러보다 눌러두다 눌러놓다 달아보다 맡아보다 뜯어보다 찔러보다 가려보다 건너보다 지내보다 새겨보다 여겨보다 흘러보다 "
    "놓아두다 버려두다 던져두다 접어놓다 덮어놓다 널어놓다 묶어가다 묵어가다 오래가다 앞서가다 첫째가다 둘째가다 장가가다 장가오다".split()
)
# 접미사 -드리다
POLITE = "부탁 축하 감사 말씀 인사 사과 연락 전화 안내 보고 추천 답변 문의 공지 제안 요청 약속 설명 양해 공유 회신 소개 상담 당부 조언 권유 확인".split()


def open_vowel(c):
    """아/어로 이어진 꼴의 끝 글자인가: 받침이 없고 ㅏㅐㅓㅔㅕㅘㅝㅙ"""
    k = ord(c) - 0xAC00
    return k % 28 == 0 and k % 588 // 28 in (0, 1, 4, 5, 6, 9, 10, 14)


if __name__ == "__main__":
    os.chdir(f"{WORK}/data")
    ok = re.compile(r"[가-힣]+")
    made = defaultdict(set)
    whole = {n + e for n in POLITE for e in ("드리", "드려")}
    listed = {w for kind, words in word_lines() if kind == "whole" for w in words}
    whole |= listed
    with mp.Pool(6) as p:
        files = sorted(glob.glob("dictx/opendict/*.xml") + glob.glob("dictx/stdict/*.xml"))
        for path, (W, _) in zip(files, p.imap(dic, files)):
            for w, pos, t0, cat, con in W:
                if t0 in ("옛말", "방언", "북한어") or " " in w or not w.endswith("다"):
                    continue
                if not any(q.strip("「」").replace("「", "").replace("」", "") in ("동사", "형용사") for q in pos):
                    continue
                b = re.sub(r"[-ㆍ^]", "", w)
                joint = "-" in w.strip("-")
                m = AUXILIARY.fullmatch(w)
                one = b[:-1] in listed or "stdict" in path and m and open_vowel(m[1][-1]) and b not in AMBIGUOUS
                for f in {b[:-1]} | {re.sub(r"\(.*?\)", "", x).strip() for x in con}:
                    f = re.sub(r"[\s-]", "", f)
                    if ok.fullmatch(f) and 3 <= len(f) <= MAXL:
                        made[f].add(joint)
                        if one:
                            whole.add(f)
    lex = json.load(open("lexicon.json", encoding="utf-8"))
    derived = sorted(f for f, s in made.items() if s == {True} and lex.get(f, 0) & C["verb"])
    json.dump(derived, open("derived_verbs.json", "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(sorted(whole), open("whole_verbs.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(len(made), len(derived), len(whole))
