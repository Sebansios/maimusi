# Linux: IBus 입력기

공용 Rust 세션과 Python Kiwi 엔진을 이용하는 IBus 어댑터입니다. Fcitx 5는
지원하지 않습니다. 0.5.3(빌드 35)부터 Debian 13과 Fedora 43의 x86-64 패키지를 배포합니다.
가상 머신의 X11과 GNOME Wayland에서 확인했으며, 물리 데스크톱과 KDE는 아직 확인하지
못했습니다. 자세한 범위는 [기능 동등성 검토](../docs/LINUX_PARITY.md)에 있습니다.

## 설치

Debian 13:

```sh
curl -LO https://dl.sebansios.com/maimusi/linux/debian/13/x86_64/maimusi_0.6.0-37_amd64.deb
sudo apt install ./maimusi_0.6.0-37_amd64.deb
```

Fedora 43:

```sh
curl -LO https://dl.sebansios.com/maimusi/linux/fedora/43/x86_64/maimusi-0.6.0-37.fc43.x86_64.rpm
sudo dnf install ./maimusi-0.6.0-37.fc43.x86_64.rpm
```

로그아웃했다가 다시 로그인한 뒤 GNOME 설정의 키보드 › 입력 소스에서 「매무시」를 더합니다.
패키지는 배포판의 Python 버전에 맞춰 만들므로 다른 배포판이나 버전은 지원하지 않습니다.

## 실행 계약

IBus 컴포넌트는 `/usr/share/ibus/component/maimusi.xml`, 실행 파일과
`adapter.py`, `libhangul_core.so`, `kiwi-python`, 공용 `engine/`은
`/usr/lib/maimusi/`에 둡니다. 실행기는 시스템 Python의 GI/IBus를 사용하고
`kiwi-python`은 잠금된 Kiwi 의존성을 가진 별도 Python을 실행합니다. 설치 시
네트워크 접근이 필요하지 않아야 합니다. 띄어쓰기 모델(`spacing.hctg`)과 공개 Kiwi 모델이
들어갑니다. 실제 패키지 의존성 및 빌드 방법은 패키징 스크립트를 따릅니다.

입력 전체를 기록하지 않습니다. 설정·등록 단어·직접 고친 경계는
`$XDG_CONFIG_HOME/maimusi/settings.json`(기본 `~/.config/maimusi/settings.json`)에
저장합니다. 설정 프로그램과 입력기가 같은 파일을 잠금·원자 교체로 공유합니다.
헬퍼 준비 중이거나 실패하면 입력을 그대로
유지하고 후보는 공용 코어가 제공하는 항목으로 대체합니다. 헬퍼 요청은 최대 2초를
기다리며 실패 시 프로세스를 정리하고 재시작을 시도합니다. 이 시간 동안 입력이
지연될 수 있습니다. Shift+Space, Backspace, 후보 선택, 포커스 이탈과 단축키는
공용 세션 정책을 따릅니다.

## 개발 검사

```sh
cargo build --offline --manifest-path core/Cargo.toml
MAIMUSI_CORE="$PWD/core/target/debug/libhangul_core.so" xvfb-run -a /usr/bin/python3 -m unittest discover -s linux/tests -p 'test_*.py' -v
PATH="$HOME/.local/bin:$PATH" linux/tests/ibus_isolated.sh
```

격리 시험은 컴포넌트를 동적으로 등록하므로 설치된 XML 검색은 검증하지 않습니다.
IBus와 D-Bus를 별도 세션에서 시험해야 하며 공통 시험만으로 실제 데스크톱 호환성을
보증하지 않습니다. Wayland/X11, GNOME/KDE, GTK/Qt/Electron 및 배포판별 검증은
별도로 필요합니다. 사용자 기본 입력기나 데스크톱 설정을 검사 과정에서 바꾸지 않습니다.

## 패키지와 검증 범위

빌드 절차는 [Linux 패키징](../packaging/linux/README.md)을 따릅니다.
Debian 계열과 Fedora 계열은 공용 어댑터를 사용하되 각각의 시스템 Python과
도구로 deb·rpm을 별도로 만듭니다. 한 배포판의 패키지를 다른 배포판에서 재사용하지 않습니다.

2026-11-17, x86-64 개발 패키지의 검증 범위는 다음과 같습니다.

| 환경 | 확인한 항목 | 미확인 항목 |
|---|---|---|
| Debian 13, proot + Xvfb | deb 빌드·의존성 해결·설치·Kiwi 실행·어댑터 시험 8개·제거·IBus 자동 검색·GTK 3 입력 및 자동 띄어쓰기 | 로그인된 데스크톱·Wayland·앱별 호환성 |
| Fedora 43, proot + Xvfb | rpm 빌드·의존성 해결·설치·Kiwi 실행·어댑터 시험 8개·제거·IBus 자동 검색·GTK 3 입력 및 자동 띄어쓰기 | 로그인된 데스크톱·Wayland·앱별 호환성 |
| Ubuntu 24.04.5, Xvfb | GTK 3 조합·자동 띄어쓰기·삭제·후보·포커스 이동, GNOME Text Editor 46.3(GTK 4)의 파일 저장, Qt 5 QTextEdit 및 Electron 45.3.3 textarea 입력 | 로그인된 GNOME·Wayland·Electron 정상 샌드박스 |
| 별도 D-Bus/Xvfb 세션 | 동적 등록한 IBus의 조합·후보·확정·포커스 이탈·두 번째 페이지 후보 클릭 | 설치 패키지의 자동 검색·Wayland·데스크톱 및 앱별 호환성 |

Debian·Fedora 설치 패키지와 Ubuntu 시험용 구성 모두 IBus가 XML을 자동 검색해
실행했습니다. GTK 3·GTK 4·Qt 5에서 공백 없이 입력한 문장을 Space로 변환하고
확정한 결과가 `나는 학교에 간다`인지 앱 버퍼 또는 저장 파일로 확인했습니다.
Ubuntu의 Electron textarea 시험은 해당 환경에서 `--no-sandbox`를 사용했습니다.
Debian 13 가상 머신에서는 샌드박스를 켠 Electron textarea에 같은 문장을 입력했습니다.
Debian 13과 Fedora 43 x86-64 가상 머신에서 DEB·RPM을 설치하고, 일반 사용자로
설정창을 열어 Space 자동 띄어쓰기를 끄면 실제 GTK 입력 결과가 바뀌는 것을
확인했습니다. [설치 후 검사](../packaging/linux/README.md#installed-package-desktop-smoke-test)로 재현합니다.

Debian의 GNOME 48과 Fedora의 GNOME 49에서 설치된 패키지로, Ubuntu의 GNOME 46에서
개발 소스로 별도 Wayland 세션을 띄웠습니다. 실제 GTK 3 자동 띄어쓰기, 한자 후보 확정,
청자 테마의 배경색, 경계 조정 버튼 표시를 확인했습니다. 재현 시험은
`linux/tests/wayland_smoke.sh`입니다. 시스템에 설치된 패키지를 시험하려면
`--installed`를 붙입니다. 물리 데스크톱 로그인, KDE Wayland,
다른 배포판, ARM64와 원격 CI는 아직 검증하지 않았습니다.

X11에서 매무시가 후보창을 직접 표시합니다. GNOME Wayland에서는 설정의
「후보창 → GNOME 확장 켜기」로 매무시 테마와 경계 조정 버튼을 연결합니다.
확장은 GNOME 46, 48, 49를 지원합니다. 그 밖의 Wayland 환경에서는 입력기 프레임워크가
기본 후보창을 표시합니다. Linux 테마의 배경은 단색이며, 스퀘어클과 유리 효과는
둥근 모서리와 단색으로 표현합니다.

## 격리 실제 앱 시험

`linux/tests/desktop_smoke.sh`는 독립 D-Bus와 Xvfb, 임시 XDG 경로에서
컴포넌트 XML을 검색하고 GTK 실제 입력과 파일 결과를 확인합니다. Kiwi 의존성을
미리 준비한 디렉터리를 `MAIMUSI_TEST_PYTHONPATH`, 검증된 글꼴 매니페스트가 있는
디렉터리를 `MAIMUSI_TEST_FONTS_DIR`로 지정하세요. GNOME Text
Editor가 있으면 저장 파일도 확인합니다. PyQt5가 설치된 Python은 선택적으로
`MAIMUSI_QT_PYTHON`으로 지정합니다. 출력과 개인정보 없는 시험 창 캡처는
`linux/build/desktop-evidence/`에 남습니다. 이 시험은 X11 격리 환경이며
Wayland는 위의 별도 시험을 사용합니다. 매무시는 IBus가 전달한 한/영 키로 한글·영문을 전환하며
한자 키로 조합 중 후보를 엽니다. 키보드와 데스크톱이 해당 키를 전달하는 범위에 따릅니다.

한/영 키가 오른쪽 Alt로 들어오는 노트북이 많고 Linux에는 이를 바꿔 주는 드라이버가 없어, 설정
`rightAltToggles`(「오른쪽 Alt로도 한/영 전환」)를 Windows와 달리 기본으로 켭니다. 오른쪽 Alt만 눌렀다 뗄 때
전환하고, 그 사이 다른 키나 클릭이 있으면 앱의 Alt 조합으로 둡니다. 전환에 쓰는 오른쪽 Alt 자체는 앱에
전달하지 않습니다(Alt만 눌러도 메뉴가 열리는 앱이 많습니다). 상태는 IBus 속성 `InputMode`로 알리므로
GNOME 상단 막대와 IBus 트레이가 `가`/`A`를 보입니다.

Electron 시험은 별도로 준비한 실행 파일을 `MAIMUSI_ELECTRON_BINARY`로 지정합니다.
기본값은 샌드박스를 유지합니다. 위 검증 환경에서 사용한 예외는
`MAIMUSI_ELECTRON_ALLOW_NO_SANDBOX=1`로 명시적으로 선택하는 시험 옵션이며,
실사용 앱의 실행 설정을 변경하지 않습니다. Electron은 제품 의존성에 추가하지 않습니다.
