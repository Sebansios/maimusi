# 띄어쓰기 모델 만들기

`build/models/spacing.hctg`를 만드는 스크립트입니다. 원자료·라벨·가중치는 저장소 밖의
`SPACING_WORK` 폴더(`data/`, `models/`)에 두고 커밋하지 않습니다. 모델의 구조와 점수는
[models/README.md](../../models/README.md)에 있습니다.

필요한 것: Python 3.12 이상, `numpy`, `torch`, `pyarrow`, `kiwipiepy`, 학습용 GPU(6GB면 됩니다).

## 자료

| 자료 | 쓰임 | 라이선스 |
|---|---|---|
| [korean-dict-nikl](https://github.com/spellcheck-ko/korean-dict-nikl)(표준국어대사전·우리말샘·한국어기초사전) | 낱말표, 뜻풀이와 용례 문장 | CC BY-SA 2.0 KR |
| [FineWeb-2](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2) 한국어 일부 | 웹 글, 커뮤니티 글 | ODC-By 1.0 |
| [KcBERT 말뭉치](https://huggingface.co/datasets/Bingsu/KcBERT_Pre-Training_Corpus) 일부 | 뉴스 댓글 | CC BY-SA 4.0 |
| [DC_inside_comments](https://huggingface.co/datasets/Dasool/DC_inside_comments) | 커뮤니티 댓글 | Apache-2.0 |
| [KorNLI](https://github.com/kakaobrain/kor-nlu-datasets) | 문장 | CC BY-SA 4.0 |
| [KLUE](https://github.com/KLUE-benchmark/KLUE) | 문장 | CC BY-SA 4.0 |
| [K-MHaS](https://github.com/adlnlp/K-MHaS) | 댓글 | CC BY-SA 4.0 |
| [NSMC](https://github.com/e9t/nsmc) | 영화평 | CC0 1.0 |
| [MASSIVE](https://github.com/alexa/massive) 한국어 | 말로 하는 명령 | CC BY 4.0 |
| [Aya](https://huggingface.co/datasets/CohereLabs/aya_dataset) 한국어 | 질문과 답 | Apache-2.0 |
| 한국어 위키백과·위키낱말사전 표제어 목록 | 이름과 새말 | CC BY-SA 4.0 |
| `new_words.txt` | 직접 적은 새말·외래어 | 저장소와 같음 |

원문에서 글자 번호와 자리 표시만 뽑아 씁니다.

## 차례

1. `dictionaries.py`: 사전에서 갈래별 낱말과 활용형, 바르게 띄어 쓴 문장을 뽑는다.
2. `corpus.py small`, `corpus.py fw <parquet…>`, `corpus.py web`: 글자마다 정답을 만든다. 사람이 쓴 띄어쓰기를
   바탕으로, 문법으로 분명한 잘못만 고치고 애매한 자리는 채점에서 뺀다. 띄어쓰기를 믿을 수 없는 댓글은 따로 모은다.
3. `mine.py <파일 수>`, `lexicon.py`: 사전에 없는 말을 말뭉치에서 찾아 낱말표에 더한다.
4. `derived.py`: 세 글자 이상인 합성·파생 용언의 활용형을 모은다(한글 맞춤법 제47항).
5. `noise.py`: 길이가 바뀌는 줄임말과 소리 나는 대로 적은 말을 만들어 둔다. 자모를 바꾸는 잡음은 학습 중에 넣는다.
6. `pack.py`: 자료별로 한 파일에 잇는다.
7. `teacher.py`: 댓글로 미리 학습된 [KcELECTRA](https://huggingface.co/beomi/KcELECTRA-base)(v2023, MIT)를 `pre/kcelectra`에
   받아 두고, 글자 단위로 띄어쓰는 큰 모델로 바꿔 학습한다(150분). 멈추면 이어서 한다.
8. `label.py 200`: 큰 모델이 2억 글자에 매긴 값을 저장한다(45분). 띄어쓰기를 믿을 수 없는 댓글에는 이 값만 쓴다.
9. `distill.py`: 그 값으로 입력기에 넣을 모델을 학습한다(110분). 자모를 바꾸거나 늘여 쓴 글(하니까아, 너어무)을 섞는다.
10. `export.py models/v3-student.pt spacing.hctg --check check.tsv`: 입력기가 읽는 파일로 바꾼다.
   `core/target/release/hc-tool check spacing.hctg check.tsv`로 실행 결과가 같은지 본다.

걸린 시간은 6GB GPU 한 장(RTX 2060)으로 잰 것입니다. `feed.py`는 7–9번이 함께 쓰는 자료 읽기입니다.
Windows에서 `distill.py`는 저장을 마친 뒤 0이 아닌 종료 코드를 남길 수 있습니다. 끝났는지는 `SMALL_DONE`으로 봅니다.
