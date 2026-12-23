#!/bin/sh
# Run from the repository root; the daemon and all XDG paths are isolated.
set -eu
root=$(pwd)
# IBus uses a Unix-domain socket whose name includes the cache path.
sandbox=$(mktemp -d /tmp/maimusi-bus.XXXXXX)
trap 'rm -rf "$sandbox"' EXIT HUP INT TERM
mkdir -p "$sandbox/data" "$sandbox/config" "$sandbox/cache" "$sandbox/runtime"
chmod 700 "$sandbox/runtime"
export XDG_DATA_HOME="$sandbox/data" XDG_CONFIG_HOME="$sandbox/config"
export XDG_CACHE_HOME="$sandbox/cache" XDG_RUNTIME_DIR="$sandbox/runtime"
export GIO_USE_VFS=local NO_AT_BRIDGE=1
unset DISPLAY WAYLAND_DISPLAY WAYLAND_SOCKET DBUS_SESSION_BUS_ADDRESS IBUS_ADDRESS IBUS_ADDRESS_FILE
export MAIMUSI_CORE="$root/core/target/debug/libhangul_core.so"
dbus-run-session -- xvfb-run -a sh -c '
  ibus-daemon -s -t none -E disable -p disable -c disable & daemon=$!
  trap '\''kill "$daemon" ${server:-} 2>/dev/null || true'\'' EXIT
  sleep 2
  /usr/bin/python3 linux/tests/ibus_server.py & server=$!
  sleep 1
  /usr/bin/python3 linux/tests/ibus_client.py
'

mkdir -p "$sandbox/data2" "$sandbox/config2" "$sandbox/cache2" "$sandbox/runtime2"
chmod 700 "$sandbox/runtime2"
export XDG_DATA_HOME="$sandbox/data2" XDG_CONFIG_HOME="$sandbox/config2"
export XDG_CACHE_HOME="$sandbox/cache2" XDG_RUNTIME_DIR="$sandbox/runtime2"
dbus-run-session -- xvfb-run -a sh -c '
  ibus-daemon -s -t none -E disable -p disable -c disable & daemon=$!
  trap '\''kill "$daemon" ${server:-} 2>/dev/null || true'\'' EXIT
  sleep 2
  /usr/bin/python3 linux/tests/ibus_click_server.py & server=$!
  sleep 1
  /usr/bin/python3 linux/tests/ibus_click_client.py
'
