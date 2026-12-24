#!/bin/bash
# X11 applications and an IBus daemon in a private D-Bus/Xvfb session.
# Run at repository root after cargo build. No installed input source is changed.
set -euo pipefail
root=$PWD
: "${MAIMUSI_TEST_PYTHONPATH:?Set to an offline-installed engine dependency directory}"
# Rebuild so a stale shared library cannot silently invalidate the test.
CARGO_TARGET_DIR="$root/core/target" "${CARGO:-cargo}" build --offline --manifest-path core/Cargo.toml
work=$(mktemp -d /tmp/maimusi-ui.XXXXXX)
cleanup() {
  for attempt in 1 2 3 4 5; do
    rm -rf "$work" 2>/dev/null && return
    sleep 1
  done
  echo "Could not remove isolated test directory: $work" >&2
  return 1
}
trap cleanup EXIT
mkdir -p "$work"/{data,config,cache,runtime,stage/engine,component}
chmod 700 "$work/runtime"
cp linux/adapter.py linux/ibus-engine-maimusi linux/candidate_window.py linux/candidate_theme.py "$work/stage/"
modules=${MAIMUSI_TEST_MODULES_DIR:-linux}
for module in settings_store.py wordbook.py platform_services.py update_notice.py preferences.py maimusi-preferences; do
  test -f "$modules/$module" || { echo "Missing test dependency: $module" >&2; exit 1; }
  cp "$modules/$module" "$work/stage/"
done
cp versions.json packaging/update-keys.json "$work/stage/"
: "${MAIMUSI_TEST_FONTS_DIR:?Set to the directory containing the verified fonts.json}"
cp "$MAIMUSI_TEST_FONTS_DIR/fonts.json" "$work/stage/"
mkdir -p "$work/config/maimusi"
printf '%s\n' '{"updateAutoCheck":false,"fontAutoDownload":false}' > "$work/config/maimusi/settings.json"
ln -s "$root/engine/hangul_ime" "$root/engine/hangul_engine_main.py" "$work/stage/engine/"
cat > "$work/stage/kiwi-python" <<'WRAPPER'
#!/bin/sh
export PYTHONPATH="$MAIMUSI_TEST_PYTHONPATH"
exec /usr/bin/python3 "$@"
WRAPPER
chmod +x "$work/stage/kiwi-python"
sed "s|/usr/lib/maimusi/ibus-engine-maimusi|$work/stage/ibus-engine-maimusi|" linux/maimusi.xml > "$work/component/maimusi.xml"
mkdir -p linux/build/desktop-evidence
rm -f linux/build/desktop-evidence/{gtk,edges,right-alt,candidate,focus,selection,live-settings,live-word,hanja,focus-learn,large-wordbook,gnome,qt,electron}.{txt,png}
export XDG_DATA_HOME="$work/data" XDG_CONFIG_HOME="$work/config" XDG_CACHE_HOME="$work/cache" XDG_RUNTIME_DIR="$work/runtime"
export IBUS_COMPONENT_PATH="$work/component:/usr/share/ibus/component" MAIMUSI_CORE="$root/core/target/debug/libhangul_core.so"
unset IBUS_ADDRESS IBUS_ADDRESS_FILE WAYLAND_DISPLAY WAYLAND_SOCKET DISPLAY
export GDK_BACKEND=x11 QT_QPA_PLATFORM=xcb ELECTRON_OZONE_PLATFORM_HINT=x11
export GIO_USE_VFS=local NO_AT_BRIDGE=1 GTK_IM_MODULE=ibus QT_IM_MODULE=ibus XMODIFIERS=@im=ibus GSETTINGS_BACKEND=memory
export TEST_EVIDENCE="$root/linux/build/desktop-evidence" MAIMUSI_TEST_STAGED="$work/stage"
timeout 180s dbus-run-session -- xvfb-run -a bash -eu -o pipefail <<'INNER'
ibus-daemon -s -t none -E disable -p disable -c disable & daemon=$!
app=''
trap 'kill ${app:-} "$daemon" 2>/dev/null || true' EXIT
sleep 3
ibus list-engine | grep -q maimusi
ibus engine maimusi
export TEST_RESULT="$TEST_EVIDENCE/gtk.txt" TEST_SCREEN="$TEST_EVIDENCE/gtk.png"
/usr/bin/python3 linux/tests/desktop_gtk.py & app=$!
sleep 6
win=$(xdotool search --name 'Maimusi Isolated GTK Test' | head -1)
xdotool windowfocus "$win"
xdotool type --delay 60 sksmsgkrrydprksek
xdotool key space
sleep 2
xdotool key Return
sleep 1
[[ $(cat "$TEST_RESULT") == '나는 학교에 간다' ]]
xdotool key F12
sleep 1
kill "$app"; wait "$app" 2>/dev/null || true; app=''
echo 'PASS GTK3 automatic spacing'
export TEST_RESULT="$TEST_EVIDENCE/edges.txt"
/usr/bin/python3 linux/tests/desktop_gtk.py & app=$!
sleep 2
win=$(xdotool search --name 'Maimusi Isolated GTK Test' | head -1)
xdotool windowfocus "$win"; xdotool type --delay 60 rksk; xdotool key BackSpace shift+space
sleep 1
[[ $(cat "$TEST_RESULT") == '가ㄴ ' ]]
kill "$app"; wait "$app" 2>/dev/null || true; app=''
echo 'PASS GTK3 Backspace and Shift+Space'
export TEST_RESULT="$TEST_EVIDENCE/right-alt.txt"
/usr/bin/python3 linux/tests/desktop_gtk.py & app=$!
sleep 2
win=$(xdotool search --name 'Maimusi Isolated GTK Test' | head -1)
# By key code (108): xdotool also presses the left key for the name Alt_R.
xdotool windowfocus "$win"; xdotool type --delay 60 rk; xdotool key 108; xdotool type --delay 60 rk
# In a shortcut Right Alt stays a modifier: the app gets Alt+x, not x, and English stays on.
xdotool keydown 108 key x keyup 108; xdotool type --delay 60 s; xdotool key 108; xdotool type --delay 60 sk; xdotool key Return
sleep 1
[[ $(cat "$TEST_RESULT") == '가rks나' ]]
kill "$app"; wait "$app" 2>/dev/null || true; app=''
echo 'PASS Right Alt alone switches between Hangul and English'
export TEST_RESULT="$TEST_EVIDENCE/candidate.txt"
/usr/bin/python3 linux/tests/desktop_gtk.py & app=$!
sleep 2
win=$(xdotool search --name 'Maimusi Isolated GTK Test' | head -1)
xdotool windowfocus "$win"; xdotool type --delay 60 gkrry; xdotool key space; sleep 2; xdotool key space; sleep 2; xdotool key Return
sleep 1
[[ $(cat "$TEST_RESULT") == '學校' ]]
kill "$app"; wait "$app" 2>/dev/null || true; app=''
echo 'PASS GTK3 candidate'
export TEST_RESULT="$TEST_EVIDENCE/focus.txt"
/usr/bin/python3 linux/tests/desktop_focus.py & app=$!
sleep 2
a=$(xdotool search --name 'Maimusi Focus Source' | head -1); b=$(xdotool search --name 'Maimusi Focus Target' | head -1)
xdotool windowfocus "$a"; xdotool type --delay 60 rk; xdotool windowfocus "$b"; sleep 1
[[ $(cat "$TEST_RESULT") == '가' ]]
xdotool windowfocus "$a"; ibus engine xkb:us::eng; sleep 1; xdotool type --delay 60 abc; sleep 1
[[ $(cat "$TEST_RESULT") == '가abc' ]]
kill "$app"; wait "$app" 2>/dev/null || true; app=''
echo 'PASS GTK3 focus and isolated IBus engine switch'
ibus engine maimusi
export TEST_RESULT="$TEST_EVIDENCE/menu-context.txt"
/usr/bin/python3 linux/tests/desktop_gtk.py & app=$!
sleep 2
win=$(xdotool search --name 'Maimusi Isolated GTK Test' | head -1)
xdotool windowfocus "$win"; sleep 1
/usr/bin/python3 linux/tests/runtime_menu_panel.py settings
sleep 3
settings_win=$(xdotool search --name '매무시 설정' | head -1)
test -n "$settings_win"
/usr/bin/python3 linux/tests/desktop_capture.py "$settings_win" "$TEST_EVIDENCE/menu-settings.png"
kill "$(xdotool getwindowpid "$settings_win")"; sleep 1
xdotool windowfocus "$win"
/usr/bin/python3 linux/tests/runtime_menu_panel.py words
sleep 3
words_win=$(xdotool search --name '매무시 설정' | head -1)
test -n "$words_win"
/usr/bin/python3 linux/tests/desktop_capture.py "$words_win" "$TEST_EVIDENCE/menu-words.png"
kill "$(xdotool getwindowpid "$words_win")"; sleep 1
kill "$app"; wait "$app" 2>/dev/null || true; app=''
echo 'PASS IBus panel settings and wordbook menus'
ibus engine maimusi
export TEST_RESULT="$TEST_EVIDENCE/live-settings.txt"
/usr/bin/python3 linux/tests/desktop_gtk.py & app=$!
sleep 2
win=$(xdotool search --name 'Maimusi Isolated GTK Test' | head -1)
xdotool windowfocus "$win"; xdotool type --delay 60 rk
PYTHONPATH="$MAIMUSI_TEST_STAGED" /usr/bin/python3 linux/tests/runtime_settings_toggle.py
xdotool windowfocus "$win"; xdotool key space; sleep 1
[[ $(cat "$TEST_RESULT") == '가 ' ]]
kill "$app"; wait "$app" 2>/dev/null || true; app=''
# Restore default for the remaining checks, through the same atomic store.
PYTHONPATH="$MAIMUSI_TEST_STAGED" /usr/bin/python3 -c 'from settings_store import SettingsStore; SettingsStore().update(lambda s: s.update(convertOnSpace=True))'
echo 'PASS preferences switch updates active IBus session'
ibus engine maimusi
export TEST_RESULT="$TEST_EVIDENCE/selection.txt"
/usr/bin/python3 linux/tests/runtime_selection_gtk.py & app=$!
sleep 2
win=$(xdotool search --name 'Maimusi Selection Test' | head -1)
xdotool windowfocus "$win"; sleep 1
xdotool key ctrl+shift+r; sleep 1; xdotool key BackSpace; xdotool key Return; sleep 1
[[ $(cat "$TEST_RESULT") == '앞 가나 뒤' ]]
kill "$app"; wait "$app" 2>/dev/null || true; app=''
echo 'PASS GTK3 selected-text re-edit'
export TEST_RESULT="$TEST_EVIDENCE/segment-property.txt"
/usr/bin/python3 linux/tests/runtime_selection_gtk.py & app=$!
sleep 2
win=$(xdotool search --name 'Maimusi Selection Test' | head -1)
xdotool windowfocus "$win"; sleep 1; xdotool key ctrl+shift+r; sleep 1
/usr/bin/python3 linux/tests/runtime_menu_panel.py maimusi.segment.shrink
sleep 1; xdotool key Return; sleep 1
[[ $(cat "$TEST_RESULT") == '앞 가나 다 뒤' ]]
kill "$app"; wait "$app" 2>/dev/null || true; app=''
PYTHONPATH="$MAIMUSI_TEST_STAGED" /usr/bin/python3 -c 'from wordbook import clear_boundaries; from settings_store import SettingsStore; clear_boundaries(SettingsStore())'
echo 'PASS panel segment property reaches active Rust session'
export TEST_RESULT="$TEST_EVIDENCE/live-word.txt"
/usr/bin/python3 linux/tests/desktop_gtk.py & app=$!
sleep 2
win=$(xdotool search --name 'Maimusi Isolated GTK Test' | head -1)
xdotool windowfocus "$win"
PYTHONPATH="$MAIMUSI_TEST_STAGED" /usr/bin/python3 linux/tests/runtime_settings_toggle.py --word-theme
xdotool windowfocus "$win"; xdotool type --delay 60 sksmsgkrrydprksek; xdotool key space; sleep 2; xdotool key Return; sleep 1
[[ $(cat "$TEST_RESULT") == '나는 학교에간다' ]]
echo 'PASS preferences word reaches running Kiwi helper'
xdotool type --delay 60 gkrry; xdotool key space; sleep 2; xdotool key space; sleep 2
candidate=$(xdotool search --name '매무시 후보' | head -1)
/usr/bin/python3 linux/tests/desktop_capture.py "$candidate" "$TEST_EVIDENCE/live-theme.png"
/usr/bin/python3 linux/tests/runtime_check_theme.py "$TEST_EVIDENCE/live-theme.png"
xdotool key Return; sleep 1
kill "$app"; wait "$app" 2>/dev/null || true; app=''
echo 'PASS preferences theme reaches real candidate window'
PYTHONPATH="$MAIMUSI_TEST_STAGED" /usr/bin/python3 -c 'from settings_store import SettingsStore; SettingsStore().update(lambda s: s.update(userWords=[], candidatePreset="glass", candidateTextSize="normal"))'
export TEST_RESULT="$TEST_EVIDENCE/hanja.txt"
/usr/bin/python3 linux/tests/desktop_gtk.py & app=$!
sleep 2
win=$(xdotool search --name 'Maimusi Isolated GTK Test' | head -1)
xdotool windowfocus "$win"; xdotool type --delay 60 gkrry; xdotool key Hangul_Hanja; sleep 2; xdotool key Return; sleep 1
[[ $(cat "$TEST_RESULT") == '學校' ]]
kill "$app"; wait "$app" 2>/dev/null || true; app=''
echo 'PASS Hangul_Hanja opens candidates during composition'
export TEST_RESULT="$TEST_EVIDENCE/focus-learn.txt"
/usr/bin/python3 linux/tests/desktop_focus.py & app=$!
sleep 2
a=$(xdotool search --name 'Maimusi Focus Source' | head -1); b=$(xdotool search --name 'Maimusi Focus Target' | head -1)
xdotool windowfocus "$a"; xdotool type --delay 60 gkrrydp; xdotool key space; sleep 2; xdotool key shift+Left; sleep 1; xdotool windowfocus "$b"; sleep 3
[[ $(cat "$TEST_RESULT") == '학교 에' ]]
PYTHONPATH="$MAIMUSI_TEST_STAGED" /usr/bin/python3 -c 'from settings_store import SettingsStore; assert {"compact":"학교에", "spaced":"학교 에"} in SettingsStore().load()["learnedBoundaries"]'
xdotool windowfocus "$b"
/usr/bin/python3 linux/tests/runtime_menu_panel.py forget
sleep 1
PYTHONPATH="$MAIMUSI_TEST_STAGED" /usr/bin/python3 -c 'from settings_store import SettingsStore; assert {"compact":"학교에", "spaced":"학교 에"} not in SettingsStore().load()["learnedBoundaries"]'
echo 'PASS panel forgets the last learned boundary'
kill "$app"; wait "$app" 2>/dev/null || true; app=''
echo 'PASS focus out learns edited boundary without duplicate commit'
PYTHONPATH="$MAIMUSI_TEST_STAGED" /usr/bin/python3 -c 'from settings_store import SettingsStore; SettingsStore().update(lambda s: s.update(convertOnSpace=False, userWords=[f"단어{i:05d}" for i in range(5000)], learnedBoundaries=[{"compact":f"경계{i:04d}","spaced":f"경계 {i:04d}"} for i in range(2000)]))'
export TEST_RESULT="$TEST_EVIDENCE/large-wordbook.txt"
/usr/bin/python3 linux/tests/desktop_gtk.py & app=$!
sleep 2
win=$(xdotool search --name 'Maimusi Isolated GTK Test' | head -1)
xdotool windowfocus "$win"
/usr/bin/python3 linux/tests/runtime_large_wordbook_keys.py
kill "$app"; wait "$app" 2>/dev/null || true; app=''
PYTHONPATH="$MAIMUSI_TEST_STAGED" /usr/bin/python3 -c 'from settings_store import SettingsStore; SettingsStore().update(lambda s: s.update(convertOnSpace=True, userWords=[], learnedBoundaries=[]))'
echo 'PASS 5000 words and 2000 boundaries: continuous GTK keystrokes'
if command -v gnome-text-editor >/dev/null; then
  ibus engine maimusi
  : > "$TEST_EVIDENCE/gnome.txt"
  gnome-text-editor --standalone "$TEST_EVIDENCE/gnome.txt" & app=$!
  sleep 7
  win=$(xdotool search --onlyvisible --pid "$app" | head -1)
  xdotool windowfocus "$win"; xdotool type --delay 60 sksmsgkrrydprksek
  xdotool key space; sleep 2; xdotool key Return; sleep 1; xdotool key ctrl+s; sleep 2
  [[ $(cat "$TEST_EVIDENCE/gnome.txt") == '나는 학교에 간다' ]]
  /usr/bin/python3 linux/tests/desktop_capture.py "$win" "$TEST_EVIDENCE/gnome.png"
  kill "$app"; wait "$app" 2>/dev/null || true; app=''
  echo 'PASS GNOME Text Editor saved text'
else
  echo 'SKIP GNOME Text Editor unavailable'
fi
if [[ -n "${MAIMUSI_QT_PYTHON:-}" ]]; then
  ibus engine maimusi
  export TEST_RESULT="$TEST_EVIDENCE/qt.txt" TEST_SCREEN="$TEST_EVIDENCE/qt.png"
  "$MAIMUSI_QT_PYTHON" linux/tests/desktop_qt.py & app=$!
  sleep 6
  win=$(xdotool search --name 'Maimusi Isolated Qt Test' | head -1)
  xdotool windowfocus "$win"; xdotool type --delay 60 sksmsgkrrydprksek
  xdotool key space; sleep 2; xdotool key Return; sleep 1
  [[ $(cat "$TEST_RESULT") == '나는 학교에 간다' ]]
  xdotool key F12; sleep 1
  kill "$app"; wait "$app" 2>/dev/null || true; app=''
  echo 'PASS Qt5 automatic spacing'
else
  echo 'SKIP Qt test interpreter not configured'
fi
if [[ -n "${MAIMUSI_ELECTRON_BINARY:-}" ]]; then
  ibus engine maimusi
  export TEST_RESULT="$TEST_EVIDENCE/electron.txt" TEST_SCREEN="$TEST_EVIDENCE/electron.png"
  electron_args=()
  if [[ "${MAIMUSI_ELECTRON_ALLOW_NO_SANDBOX:-0}" == 1 ]]; then
    echo 'Electron test only: OS sandbox disabled by explicit test option' >&2
    electron_args+=(--no-sandbox)
  fi
  "$MAIMUSI_ELECTRON_BINARY" "${electron_args[@]}" linux/tests/desktop_electron.js & app=$!
  sleep 7
  win=$(xdotool search --name 'Maimusi Isolated Electron Test' | head -1)
  xdotool windowfocus "$win"; xdotool type --delay 60 sksmsgkrrydprksek
  xdotool key space; sleep 2; xdotool key Return; sleep 1
  [[ $(cat "$TEST_RESULT") == '나는 학교에 간다' ]]
  xdotool key F12; sleep 1
  kill "$app"; wait "$app" 2>/dev/null || true; app=''
  echo 'PASS Electron textarea automatic spacing'
else
  echo 'SKIP Electron test binary not configured'
fi
INNER
