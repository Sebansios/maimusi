# Maimusi (매무시)

[한국어](README.md) | English

Maimusi is a Korean (Hangul) input method with automatic word spacing. Type a whole sentence without spaces, press **Space**, and the sentence is spaced for you. It runs on macOS, Windows and Linux.

**[Download](https://mms.sebansios.com/download/)** · [Manual](https://mms.sebansios.com/docs/) · [Privacy](https://mms.sebansios.com/privacy/) · [Contact](https://mms.sebansios.com/feedback/) (the website is in Korean)

![Composing Hangul and spacing a sentence automatically](docs/assets/readme-demo.gif)

![Replacing the word 지구 (Earth) with an emoji in the candidate window](docs/assets/readme-candidates.gif)

```
나는학교에간다        ⎵ →  나는 학교에 간다        (I go to school)
아버지가방에들어가신다  ⎵ →  아버지가 방에 들어가신다  (Father goes into the room)
```

- **Spacing:** the engine reads the whole sentence together with dictionary data, and also handles casual writing, loanwords and misspelled sentences. On test sentences not used in development, it spaced the entire sentence correctly in 94.3% of 210 general sentences and 87.8% of 90 misspelled ones.
- **Spacing rules:** for many auxiliary verbs, compound nouns and counters, Korean orthography accepts both the spaced and the joined form. You choose which one you want in the settings, which are in Korean.
- **Candidates:** convert a word to Hanja, emoji, symbols, units, dates or romanization (Revised Romanization, McCune–Reischauer, Yale).
- **Corrections:** move a word boundary with Shift + ← →, and Maimusi can remember it for next time.
- **Privacy:** sentences are processed on your device and are not sent to a server. The words you register and the spacing you correct can be stored on your device.

## Supported systems

| System | Requirements | Built on |
|---|---|---|
| macOS | macOS 13 or later, Apple Silicon recommended | InputMethodKit |
| Windows | Windows 10 version 1809 or later, 64-bit | Text Services Framework (TSF) |
| Linux | Debian 13 or Fedora 43, x86-64 | IBus |

- On Intel Macs, only romanization and full-width candidates are available.
- The Linux version was tested in virtual machines (X11 and GNOME Wayland), not on a physical desktop or KDE. Fcitx 5 is not supported.
- ARM64 PCs need Windows 11. The ARM64 components have not been tested on a real device.
- The only keyboard layout is Dubeolsik (2-set, KS X 5002).

## Installation

Get the file for your system from the [download page](https://mms.sebansios.com/download/).

- **macOS:** open the installer. The app is not notarized by Apple, so if macOS blocks it, click **Done**, then **Open Anyway** in System Settings › Privacy & Security. After installing, choose Maimusi from the input menu in the menu bar. If it is not there, add it under System Settings › Keyboard › Input Sources › Korean.
- **Windows:** run the installer. It is not code-signed, so if the “Windows protected your PC” window appears, click **More info**, then **Run anyway**. After installing, press Windows + Space and choose Maimusi.
- **Debian 13:** `sudo apt install ./maimusi_*_amd64.deb`
- **Fedora 43:** `sudo dnf install ./maimusi-*.fc43.x86_64.rpm`

On Linux, log out and back in, then add Maimusi under Settings › Keyboard › Input Sources in GNOME.

Restart any app that was already open before typing in it.

## Keys

| Key | Action |
|---|---|
| Space | Space the sentence. Press again for the next candidate of the selected word |
| Keep typing | Accept the result with a space and continue |
| Enter | Accept the result |
| ← → | Select another word |
| Shift + ← → | Move the end of the selected word by one syllable |
| ↑ ↓, 1–9 | Choose a candidate |
| Esc | Return to the text before spacing |
| Shift + Space | Accept the text exactly as typed, followed by a space |

## Source and license

The source is published for reading. It is **not** released under an open-source license: Copyright © 2026 Sebansios. All rights reserved. Third-party components keep their own licenses. The installers are free to use under the license agreement included with them. See [LICENSE](LICENSE) and [docs/LICENSING.md](docs/LICENSING.md).

The spacing engine is written in Rust ([core/](core)). Candidates come from a helper that uses the [Kiwi](https://github.com/bab2min/Kiwi) morphological analyzer. The developer documentation in [docs/](docs) is in Korean.
