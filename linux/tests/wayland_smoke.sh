#!/bin/bash
# A headless GNOME compositor on a private session bus; never uses the login desktop.
set -euo pipefail
root=$PWD
case "${1:-}" in
  --installed)
    extension_source=/usr/share/gnome-shell/extensions/maimusi@sebansios.com
    runtime_source=/usr/lib/maimusi
    test -r "$runtime_source/engine/hangul_ime/ime_service.py"
    unset IBUS_COMPONENT_PATH MAIMUSI_CORE
    ;;
  '')
    : "${MAIMUSI_TEST_PYTHONPATH:?Set to an offline-installed engine dependency directory}"
    CARGO_TARGET_DIR="$root/core/target" "${CARGO:-cargo}" build --offline --manifest-path core/Cargo.toml
    extension_source="$root/linux/gnome-extension"
    ;;
  *)
    echo 'Usage: linux/tests/wayland_smoke.sh [--installed]' >&2
    exit 2
    ;;
esac
work=$(mktemp -d /tmp/maimusi-wl.XXXXXX)
cleanup() {
  # The isolated document portal may take a moment to unmount after its bus exits.
  for attempt in 1 2 3 4 5; do
    if ! mountpoint -q "$work/runtime/doc" && rm -rf "$work" 2>/dev/null; then return; fi
    sleep 1
  done
  echo "Isolated portal mount still active; retained test directory: $work" >&2
  return 1
}
trap cleanup EXIT
mkdir -p "$work"/{config,cache,data,runtime}
chmod 700 "$work/runtime"
if [ "${1:-}" != --installed ]; then
  runtime_source="$work/stage"
  mkdir -p "$runtime_source/engine" "$work/component"
  cp linux/*.py linux/ibus-engine-maimusi linux/maimusi-preferences "$runtime_source/"
  cp packaging/update-keys.json versions.json "$runtime_source/"
  ln -s "$root/engine/hangul_ime" "$root/engine/hangul_engine_main.py" "$runtime_source/engine/"
  cat > "$runtime_source/kiwi-python" <<'WRAPPER'
#!/bin/sh
export PYTHONPATH="$MAIMUSI_TEST_PYTHONPATH"
exec /usr/bin/python3 "$@"
WRAPPER
  chmod +x "$runtime_source/kiwi-python"
  sed "s|/usr/lib/maimusi/ibus-engine-maimusi|$runtime_source/ibus-engine-maimusi|" linux/maimusi.xml > "$work/component/maimusi.xml"
  export IBUS_COMPONENT_PATH="$work/component:/usr/share/ibus/component"
  export MAIMUSI_CORE="$root/core/target/debug/libhangul_core.so"
fi
export XDG_CONFIG_HOME="$work/config" XDG_CACHE_HOME="$work/cache" XDG_DATA_HOME="$work/data" XDG_RUNTIME_DIR="$work/runtime"
unset DISPLAY WAYLAND_DISPLAY WAYLAND_SOCKET IBUS_ADDRESS IBUS_ADDRESS_FILE DBUS_SESSION_BUS_ADDRESS
export XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=GNOME GSETTINGS_BACKEND=dconf
export LIBGL_ALWAYS_SOFTWARE=1 GDK_BACKEND=wayland GTK_IM_MODULE=ibus WAYLAND_DISPLAY=maimusi-test
export GIO_USE_VFS=local NO_AT_BRIDGE=1
mkdir -p linux/build/wayland-evidence
export TEST_RESULT="$root/linux/build/wayland-evidence/gtk.txt"
export TEST_SHELL_LOG="$root/linux/build/wayland-evidence/shell.log"
export TEST_CANDIDATE_RESULT="$root/linux/build/wayland-evidence/candidate.json"
export TEST_CANDIDATE_SCREENSHOT="$root/linux/build/wayland-evidence/candidate.png"
export TEST_SHELL_STATE="$work/shell-state.json" TEST_NOTICE_SCREENSHOT="$root/linux/build/wayland-evidence/notice.png"
export TEST_INDICATOR_SCREENSHOT="$root/linux/build/wayland-evidence/indicator.png" TEST_RUNTIME="$runtime_source"
rm -f "$TEST_NOTICE_SCREENSHOT" "$TEST_INDICATOR_SCREENSHOT" "$TEST_RESULT" "$TEST_CANDIDATE_RESULT" "$TEST_CANDIDATE_SCREENSHOT"
extension="$XDG_DATA_HOME/gnome-shell/extensions/maimusi@sebansios.com"
mkdir -p "$extension"
cp "$extension_source/metadata.json" "$extension/"
cp "$extension_source/extension.js" "$extension/implementation.js"
cp linux/tests/wayland_candidate_probe.js "$extension/extension.js"
PYTHONPATH="$runtime_source" /usr/bin/python3 - <<'PYSETTINGS'
from settings_store import SettingsStore
SettingsStore().update(lambda values: values.update(updateAutoCheck=False, fontAutoDownload=False,
                                                    candidatePreset='celadon'))
PYSETTINGS
timeout 120s dbus-run-session -- bash -eu <<'INNER'
gsettings set org.gnome.desktop.input-sources sources "[('ibus', 'maimusi')]"
gsettings set org.gnome.shell disable-user-extensions false
gsettings set org.gnome.shell enabled-extensions '[]'
gnome-shell --headless --wayland --wayland-display=maimusi-test --virtual-monitor=960x720 --no-x11 > "$TEST_SHELL_LOG" 2>&1 & shell_pid=$!
trap 'kill "$shell_pid" 2>/dev/null || true; wait "$shell_pid" 2>/dev/null || true' EXIT
ready=0
for attempt in $(seq 1 25); do
  if gdbus introspect --session --dest org.gnome.Mutter.RemoteDesktop --object-path /org/gnome/Mutter/RemoteDesktop > /dev/null 2>&1; then ready=1; break; fi
  kill -0 "$shell_pid"
  sleep 1
done
test "$ready" = 1
sleep 4
gnome-extensions list | grep -Fxq 'maimusi@sebansios.com'
gnome-extensions enable 'maimusi@sebansios.com'
/usr/bin/python3 linux/tests/wayland_input.py
INNER
