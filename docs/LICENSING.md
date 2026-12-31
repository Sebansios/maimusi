# 라이선스

## 저장소 자체 소스: 기본 저작권 유지

자체 소스와 문서는 `Copyright © 2026 Sebansios. All rights reserved.`로 공개합니다.
[루트 LICENSE](../LICENSE)는 저작권과 현재의 이용 허락 범위를 안내하는 고지입니다.
GitHub 약관에 따른 열람·포크와 법령상 권리는 유지하며, 공개 자체로 별도의
오픈소스 재사용·수정·재배포 허락을 부여하지 않습니다.
제3자 구성 요소는 해당 라이선스를 계속 따릅니다.

공식 배포 패키지의 무료 사용은 아래 EULA로 별도 허용합니다.
소스 고지와 제품 EULA를 구분하며, 학습 말뭉치·제한 모델을 이 저장소에 포함하지 않습니다.

## 자체 코드: 무료 배포 사용권 계약 (0.5.0부터)

현재 배포 패키지의 자체 코드(core, macos, windows, engine의 원저작 부분, tools)는 **무료 배포용 최종 사용자
사용권 계약(EULA)**으로 배포합니다. 소스 공개는 기존 제품 배포 조건을 변경하지 않습니다.
공개 절차는 [공개 소스 관리](PUBLIC_SOURCE.md)를 따릅니다. 원문은 [`packaging/LICENSE.txt.in`](../packaging/LICENSE.txt.in)이며,
빌드할 때 [`packaging/product.env`](../packaging/product.env)의 제품명·게시자(Sebansios)·웹사이트·문의
메일을 채워 앱의 `Contents/Resources/Licenses/LICENSE.txt`(Windows는 설치 폴더의 `Licenses\LICENSE.txt`),
설치 프로그램의 사용권 계약 화면, 배포 zip에 넣습니다.

요점: 개인·업무용 무료 사용, 설치 대수 제한 없음 / 판매·공식 배포처 외 재배포·수정 배포 금지 /
베타 고지 / 입력 내용 비수집 / 제3자 오픈소스 라이선스 우선(LGPL 라이브러리 교체·디버깅 목적 분석 허용) /
무보증 / 책임 제한(고의·중과실 제외, 약관규제법 고려) / 대한민국 법 준거.

저작권 표기는 `Copyright © 2026 Sebansios. All rights reserved.`이며 실명과 개인 메일은 어떤 배포물에도
넣지 않습니다. 향후 자체 소스의 이용 조건을 변경할 수 있으나, 외부 기여자의 권리와
제3자 구성 요소의 조건은 별도로 확인합니다.
이 계약서는 법률 자문을 거친 문서가 아니므로, 유료화나 기업 배포 전에는 전문가 검토를 받습니다.

## 제3자 구성 요소와의 관계

- **Kiwi / kiwipiepy / 모델 (LGPL)**: 별도 헬퍼 프로세스로 실행되고 파일이 교체 가능한 형태로 들어
  있습니다. 자체 코드는 어떤 라이선스든 괜찮고, 배포물에 LGPL 전문·고지·소스 위치를 넣으면 됩니다
  (빌드가 `Licenses/engine/`에 자동 수집).
- **libhangul 한자 사전 데이터 (BSD-3-Clause)**, **Unicode Emoji / CLDR (Unicode License v3)**:
  고지 유지 조건만 있습니다.
- **PyInstaller 부트로더**: GPL + 예외 조항으로, 동결한 프로그램의 배포를 제한하지 않습니다.
- **Windows 파이썬 런타임**: 동결한 엔진에 python313.dll과 함께 OpenSSL(Apache-2.0)·libffi(MIT) 등과
  Microsoft 재배포 런타임(VCRUNTIME140, UCRT)이 들어갑니다. 이 고지와 Microsoft 배포 조건은 Windows용 Python의
  `LICENSE.txt`에 있고 빌드가 `Licenses/engine/Python-LICENSE.txt`로 복사합니다. Microsoft 배포 조건(최종 사용자가
  재배포 코드를 보호하는 조건에 동의할 것)은 EULA 제5조에 넣었습니다. 입력기 DLL·설정 프로그램은 C 런타임을 정적
  링크합니다(/MT).

## 띄어쓰기 모델 (`spacing.hctg`)

0.6.0부터 띄어쓰기 모델은 공개 자료로만 학습한다. 자료와 라이선스 목록은
[tools/spacing/README.md](../tools/spacing/README.md), 배포물에 넣는 고지는 `THIRD_PARTY_NOTICES.md`에 있다.

- 파일 안의 **낱말표**는 국립국어원 사전 3종(CC BY-SA 2.0 KR), 위키백과·위키낱말사전 표제어(CC BY-SA 4.0)에서
  만든 2차적저작물로 보고, 같은 조건(CC BY-SA)으로 제공한다. 낱말은 5바이트 해시로 들어 있고, 만드는 방법은
  `tools/spacing/`에 공개한다. EULA 제2조의 재배포 제한은 이 부분에 적용하지 않는다(EULA 제5조).
- **가중치**는 학습 자료의 문장을 담지 않은 수치다. 자료의 출처를 모두 적는다. 학습에 쓴 큰 모델은
  KcELECTRA-base v2023(MIT)에서 시작했다. 큰 모델은 배포하지 않고 출처만 적는다.
- OPELA(CC BY-NC-SA 4.0)는 평가에만 쓴다.

### 국립국어원 「모두의 말뭉치」

0.5.4까지의 배포물에 든 경량 모델(`spacing.hspm`)과 경계 보정 모델(`boundary-refiner.npz`)은 「모두의 말뭉치」로
학습했다. 약정 제3조 1항에 따른 결과물 공개 승인(신청 2026-10-07, 확인 2026-10-14)은 그 두 모델에 대한 것이다.
새 모델은 이 말뭉치를 쓰지 않으므로 그 승인과 관계가 없다. 말뭉치로 학습한 비교용 모델은 내부 평가에만 쓰고
배포하지 않는다. 배포하려면 새로 승인을 받아야 한다.

이용 기간(~2027-01-01)이 끝나면 말뭉치 원본·추출본·학습 cache를 파기한다(약정 제3조 8항).

## 소스 저장소와 모델의 구분

위 제품 배포 승인과 제3자 조건은 소스 저장소의 학습 자료·모델 재배포 허가를 뜻하지 않습니다.
학습 원문과 모델 파일은 소스 Git에 포함하지 않습니다. [모델 준비](../models/README.md)를 참고하세요.
