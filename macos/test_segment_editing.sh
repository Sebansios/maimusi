#!/bin/bash
# Build and run a standalone AppKit test; never launch/register an IMK bundle.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/build/segment-editing"
mkdir -p "$OUT"
cargo build --offline --manifest-path "$ROOT/core/Cargo.toml" --lib
# 앱의 원본을 그대로 쓴다(main.swift만 빼고). 파일이 나뉘어도 이 목록을 고칠 일이 없다.
sources=()
for f in "$ROOT"/macos/Sources/*.swift; do
    [ "$(basename "$f")" = main.swift ] || sources+=("$f")
done
xcrun swiftc -swift-version 5 -import-objc-header "$ROOT/core/include/hangul_core.h" \
    "${sources[@]}" "$ROOT/macos/Tests/SegmentEditingHarness.swift" \
    "$ROOT/core/target/debug/libhangul_core.a" \
    -framework Cocoa -framework InputMethodKit \
    -o "$OUT/SegmentEditingHarness"
"$OUT/SegmentEditingHarness" "$OUT"
