#!/usr/bin/env bash
# Build on the target distribution, using a pre-populated offline wheelhouse.
set -euo pipefail
# Package files must be readable by desktop users regardless of the build shell's umask.
umask 022
root=$(cd "$(dirname "$0")/.." && pwd)
format=${1:-}
wheelhouse=${WHEELHOUSE:?Set WHEELHOUSE to an offline wheel directory}
# Without the bundled subset the candidate window cannot fetch the full font either.
FONTS=${FONTS:?Set FONTS to the directory made by macos/tools/prepare_fonts.py, or to "none"}
# Spacing model of the core (.hctg). "none" lets the helper space text.
MODEL=${MODEL:-$root/build/models/spacing.hctg}
[ "$MODEL" = none ] || [ -f "$MODEL" ] || { echo "Missing spacing model: $MODEL" >&2; exit 1; }
. "$root/packaging/product.env"
case "$format" in deb|rpm) ;; *) echo 'Usage: WHEELHOUSE=/path/to/wheels linux/package.sh deb|rpm' >&2; exit 2;; esac
for f in linux/ibus-engine-maimusi linux/adapter.py linux/maimusi.xml linux/settings_store.py linux/preferences.py linux/maimusi-preferences linux/candidate_window.py linux/candidate_theme.py linux/wordbook.py linux/platform_services.py linux/update_notice.py; do
  test -f "$root/$f" || { echo "Missing runtime file: $f" >&2; exit 1; }
done
version=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["product"])' "$root/versions.json")
build=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["build"])' "$root/versions.json")
[[ $build =~ ^[0-9]+$ ]] || exit 1
python3 - "$root/engine/requirements.lock" "$root/packaging/linux/requirements.txt" <<'PYCODE'
import sys
from pathlib import Path
locked = {line.strip().lower() for line in Path(sys.argv[1]).read_text().splitlines() if line.strip() and not line.startswith('#')}
requested = {line.strip().lower() for line in Path(sys.argv[2]).read_text().splitlines() if line.strip() and not line.startswith('#')}
if not requested or not requested <= locked:
    sys.exit('Linux runtime requirements differ from engine/requirements.lock')
PYCODE
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 1
out="$root/linux/build/package-$format"
rm -rf "$out"
mkdir -p "$out/stage/usr/lib/maimusi" "$out/stage/usr/share/ibus/component" "$out/stage/usr/share/doc/maimusi/licenses"
stage="$out/stage"
lib="$stage/usr/lib/maimusi"
export RUSTFLAGS="--remap-path-prefix=$root=/src --remap-path-prefix=$HOME=/build"
CARGO_TARGET_DIR="$root/linux/build/cargo" cargo build --manifest-path "$root/core/Cargo.toml" --release --locked
install -m755 "$root/linux/build/cargo/release/libhangul_core.so" "$lib/"
[ "$MODEL" = none ] || install -m644 "$MODEL" "$lib/spacing.hctg"
install -m755 "$root/linux/ibus-engine-maimusi" "$lib/"
install -m644 "$root/linux/adapter.py" "$lib/"
install -m644 "$root/linux/"{settings_store.py,preferences.py,candidate_window.py,candidate_theme.py,wordbook.py,platform_services.py,update_notice.py} "$lib/"
install -m755 "$root/linux/maimusi-preferences" "$lib/"
install -m644 "$root/versions.json" "$lib/versions.json"
install -m644 "$root/packaging/update-keys.json" "$lib/update-keys.json"
if [ "$FONTS" != none ]; then
  python3 - "$FONTS" <<'PYCODE'
import hashlib, json, pathlib, sys
root = pathlib.Path(sys.argv[1])
entries = json.loads((root / 'fonts.json').read_bytes())
expected = {'NotoSansCJKkr-Regular.otf': 'Noto Sans CJK KR', 'NotoSerifCJKkr-Regular.otf': 'Noto Serif CJK KR'}
if not isinstance(entries, list) or len(entries) != len(expected):
    sys.exit('Invalid font manifest')
for entry in entries:
    name = entry.get('file')
    if name not in expected or entry.get('family') != expected.pop(name) or entry.get('license') != 'SIL Open Font License 1.1':
        sys.exit('Invalid font metadata')
    data = (root / name).read_bytes()
    if len(data) != entry.get('bytes') or hashlib.sha256(data).hexdigest() != entry.get('sha256'):
        sys.exit('Font subset verification failed')
if expected:
    sys.exit('Missing font subset')
PYCODE
  install -m644 "$FONTS/fonts.json" "$lib/fonts.json"
  install -m644 "$root/tools/license-texts/OFL-1.1.txt" "$stage/usr/share/doc/maimusi/licenses/NotoCJK-OFL.txt"
  mkdir -p "$stage/usr/share/fonts/maimusi"
  install -m644 "$FONTS/NotoSansCJKkr-Regular.otf" "$FONTS/NotoSerifCJKkr-Regular.otf" "$stage/usr/share/fonts/maimusi/"
fi
mkdir -p "$stage/usr/share/applications"
install -m644 "$root/packaging/linux/maimusi-preferences.desktop" "$stage/usr/share/applications/"
icons="$stage/usr/share/icons/hicolor"
for n in 16 24 32; do install -Dm644 "$root/packaging/icon/maimusi-$n.svg" "$icons/${n}x$n/apps/maimusi.svg"; done
install -Dm644 "$root/packaging/icon/maimusi.svg" "$icons/scalable/apps/maimusi.svg"
install -Dm644 "$root/packaging/icon/maimusi-symbolic.svg" "$icons/symbolic/apps/maimusi-symbolic.svg"
extension="$root/linux/gnome-extension"
if [ -d "$extension" ]; then
  test -f "$extension/metadata.json" && test -f "$extension/extension.js" || { echo 'Incomplete GNOME extension' >&2; exit 1; }
  extension_dest="$stage/usr/share/gnome-shell/extensions/maimusi@sebansios.com"
  mkdir -p "$extension_dest"
  cp -a "$extension/." "$extension_dest/"
fi
install -m644 "$root/linux/maimusi.xml" "$stage/usr/share/ibus/component/maimusi.xml"
mkdir -p "$lib/engine"
cp -a "$root/engine/hangul_ime" "$lib/engine/"
install -m644 "$root/engine/hangul_engine_main.py" "$lib/engine/"
find "$lib/engine" -type d -name __pycache__ -prune -exec rm -rf {} +
python3 -m pip install --no-index --find-links "$wheelhouse" --only-binary=:all: --no-compile --target "$lib/python" -r "$root/packaging/linux/requirements.txt"
# Remove wheel test fixtures and generated command wrappers; the latter can
# contain the build machine's interpreter path and are not used by the app.
rm -rf "$lib/python/bin"
find "$lib/python" -type d -name tests -prune -exec rm -rf {} +
cat > "$lib/kiwi-python" <<'SH'
#!/bin/sh
export PYTHONPATH="/usr/lib/maimusi/python"
exec /usr/bin/python3 "$@"
SH
chmod 755 "$lib/kiwi-python"
# No model but the spacing model belongs in the package.
if find "$stage" \( -iname '*.hspm' -o -iname '*.npz' -o -name '*.pyc' \) -print | grep .; then echo 'Forbidden model or bytecode in payload' >&2; exit 1; fi
licenses="$stage/usr/share/doc/maimusi/licenses"
python3 "$root/packaging/render.py" "$root/packaging/LICENSE.txt.in" "$licenses/LICENSE.txt" 'NAME_KO=매무시' 'NAME_EN=Maimusi' 'COPYRIGHT=Copyright © 2026 Sebansios. All rights reserved.' 'PUBLISHER=Sebansios' 'SUPPORT_EMAIL=admin@sebansios.com' "WEBSITE=$WEBSITE"
cp "$root/THIRD_PARTY_NOTICES.md" "$licenses/"
cp "$root/tools/license-texts/LGPL-3.0.txt" "$root/tools/license-texts/GPL-3.0.txt" "$licenses/"
cp "$root/packaging/linux/THIRD_PARTY_LINUX.md" "$licenses/"
cp "$root/packaging/linux/PRIVACY.md" "$licenses/"
mkdir "$licenses/unicode-segmentation"
cp "$root/core/vendor/unicode-segmentation-1.12.0"/LICENSE-* "$licenses/unicode-segmentation/"
# Wheel metadata and license files remain alongside their corresponding modules.
# cp keeps the checkout's modes, even under the build umask. Everything here,
# licences included, is read by desktop users.
chmod -R a+rX "$stage/usr"
if find "$stage/usr" ! -perm -a+r -print | grep .; then echo 'Unreadable files in payload' >&2; exit 1; fi
python3 "$root/tools/privacy_scan.py" "$stage"
if [ "$format" = deb ]; then
  mkdir "$stage/DEBIAN"
  arch=$(dpkg --print-architecture)
  py_minor=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
  py_next=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor + 1}")')
  size=$(du -sk "$stage/usr" | cut -f1)
  command -v dpkg-shlibdeps >/dev/null
  mkdir -p "$out/shlib/debian"
  cat > "$out/shlib/debian/control" <<'CONTROL'
Source: maimusi
Section: utils
Priority: optional
Maintainer: Sebansios <admin@sebansios.com>

Package: maimusi
Architecture: any
Description: Hangul input method with automatic spacing
CONTROL
  # NumPy's hash-named private libraries live beside its extension modules.
  shlibs=$(cd "$out/shlib" && find "$lib" -type f -name '*.so*' -print0 |
    xargs -0 dpkg-shlibdeps -O --ignore-missing-info -l"$lib/python/numpy.libs")
  shlibs=${shlibs#shlibs:Depends=}
  test -n "$shlibs"
  cat > "$stage/DEBIAN/control" <<CONTROL
Package: maimusi
Version: $version-$build
Architecture: $arch
Maintainer: Sebansios <admin@sebansios.com>
Installed-Size: $size
Depends: python3 (>= $py_minor), python3 (<< $py_next), python3-gi, python3-cryptography, gir1.2-ibus-1.0, gir1.2-gtk-3.0, fontconfig, fonts-noto-color-emoji, ibus, $shlibs
Section: utils
Priority: optional
Homepage: $WEBSITE/
Description: Hangul input method with automatic spacing
 Maimusi provides an IBus input method and a local spacing engine.
CONTROL
  dpkg-deb --root-owner-group --build "$stage" "$out/maimusi_${version}-${build}_${arch}.deb"
else
  command -v rpmbuild >/dev/null
  mkdir -p "$out/rpmbuild/"{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}
  sed -e "s/@VERSION@/$version/g" -e "s/@BUILD@/$build/g" "$root/packaging/linux/maimusi.spec.in" > "$out/rpmbuild/SPECS/maimusi.spec"
  rpmbuild -bb --define "_buildhost localhost" --define "python_abi $(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')" --define "_topdir $out/rpmbuild" --define "maimusi_stage $stage" --define "maimusi_fonts $([ -n "${FONTS:-}" ] && printf 1 || printf 0)" --define "maimusi_gnome_extension $([ -d "$extension" ] && printf 1 || printf 0)" "$out/rpmbuild/SPECS/maimusi.spec"
fi
