# README 데모

`readme-demo.gif`는 공식 매무시 페이지의 자모 조합·띄어쓰기 데모를 고정 예문으로 다시 그린 GIF입니다. 실제 입력 화면을 녹화한 영상은 아닙니다. 원본 페이지의 어두운 색상, 테두리, 프롬프트, 조합 밑줄, 공백이 벌어지는 동작과 대기 시간을 따르며, 글꼴은 시스템 글꼴로 대체했습니다. 개인정보가 없는 예문을 고정하여 반복합니다.

macOS에서 Swift가 설치된 상태로 저장소 루트에서 다음 명령을 실행하면 생성됩니다.

```sh
python3 tools/make_readme_demo.py
```

렌더러 실행 파일은 임시 디렉터리에만 생성합니다.

`readme-candidates.gif`는 고정 예문을 띄어 쓴 뒤 ←로 `지구에`를 고르고 ↓로 🌍를 골라 Enter로 확정하는 데모입니다. 후보 창은 앱의 `CandidateView`로 그리며, 색은 위 데모에 맞춘 테마, 배치는 `가로`에 번호와 설명을 끈 것입니다. 후보와 설명은 0.6.0에서 기본 설정으로 실제로 나온 것을 옮겼습니다. 후보가 바뀌면 `tools/make_readme_candidates.py`의 목록을 고칩니다.

```sh
python3 tools/make_readme_candidates.py
```
