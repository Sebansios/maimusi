#!/bin/sh
# Run after installing the package, in an isolated user session.
set -eu
test -r /usr/lib/maimusi/engine/hangul_ime/ime_service.py || {
    echo 'The desktop user cannot read the installed engine modules' >&2
    exit 1
}
if [ "${1:-}" = --session ]; then
    ibus-daemon -s -E disable -p disable -c disable &
    daemon=$!
    app=
    trap 'kill "$daemon" ${app:+"$app"} 2>/dev/null || true' EXIT HUP INT TERM
    deadline=$(($(date +%s) + 20))
    until ibus list-engine 2>/dev/null | grep -q 'maimusi -'; do
        if [ "$(date +%s)" -ge "$deadline" ]; then
            echo 'Installed engine was not discovered by IBus' >&2
            exit 1
        fi
        sleep 1
    done
    ibus engine maimusi
    export GTK_IM_MODULE=ibus GDK_BACKEND=x11
    # Each attempt uses a fresh, disposable entry. A helper which is still
    # starting may return unchanged text; never accept that as success.
    check_text() {
        keys=$1 expected=$2 add_space=$3
        deadline=$(($(date +%s) + 40))
        while :; do
            rm -f "$MAIMUSI_TEST_RESULT"
            /usr/bin/python3 "$MAIMUSI_TEST_DIR/installed-gtk-smoke.py" &
            app=$!
            window=$(xdotool search --sync --name '^Maimusi installed package smoke$' | head -n 1)
            xdotool windowfocus --sync "$window"
            xdotool type --delay 100 "$keys"
            if [ "$add_space" = yes ]; then xdotool key space; fi
            xdotool key Return
            sleep 1
            xdotool key Return
            wait "$app"
            app=
            actual=$(cat "$MAIMUSI_TEST_RESULT")
            [ "$actual" != "$expected" ] || return 0
            if [ "$(date +%s)" -ge "$deadline" ]; then
                printf 'Expected %s, got %s\n' "$expected" "$actual" >&2
                return 1
            fi
            echo 'Helper not ready or result incorrect; retrying with a fresh entry' >&2
            sleep 1
        done
    }
    check_text rksk '가나' no
    check_text sksmsgkrrydprksek '나는 학교에 간다' yes
    PYTHONPATH=/usr/lib/maimusi /usr/bin/python3 - <<'PYSETTINGS'
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk
from preferences import Preferences
from settings_store import SettingsStore

preferences = Preferences()
preferences.show_all()
while Gtk.events_pending():
    Gtk.main_iteration()
preferences.controls['convertOnSpace'].set_active(False)
while Gtk.events_pending():
    Gtk.main_iteration()
assert SettingsStore().load()['convertOnSpace'] is False
preferences.destroy()
PYSETTINGS
    check_text sksmsgkrrydprksek '나는학교에간다 ' yes
    echo 'PASS: installed IBus engine auto-discovered; GTK input follows saved settings'
    exit 0
fi
MAIMUSI_TEST_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
export MAIMUSI_TEST_DIR
sandbox=$(mktemp -d "${TMPDIR:-/tmp}/maimusi-test.XXXXXX")
trap 'rm -rf "$sandbox"' EXIT HUP INT TERM
export XDG_DATA_HOME="$sandbox/data" XDG_CONFIG_HOME="$sandbox/config" XDG_CACHE_HOME="$sandbox/cache" XDG_RUNTIME_DIR="$sandbox/run" MAIMUSI_TEST_RESULT="$sandbox/result"
mkdir -p "$XDG_DATA_HOME" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"
mkdir -m 700 "$XDG_CONFIG_HOME/maimusi"
(
    umask 077
    printf '%s\n' '{"updateAutoCheck":false,"fontAutoDownload":false}' > "$XDG_CONFIG_HOME/maimusi/settings.json"
)
export GIO_USE_VFS=local NO_AT_BRIDGE=1 PYTHONDONTWRITEBYTECODE=1 GSETTINGS_BACKEND=memory
unset DBUS_SESSION_BUS_ADDRESS DISPLAY WAYLAND_DISPLAY WAYLAND_SOCKET IBUS_ADDRESS IBUS_ADDRESS_FILE
timeout 150 dbus-run-session -- xvfb-run -a "$0" --session
