#!/bin/bash
# Build the DeskDive engine and the OCR helper into bin/.
#   DESKDIVE_SRC=/path/to/DeskDive bash scripts/build_deskdive.sh
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="${DESKDIVE_SRC:-$HOME/Downloads/DeskDive-main}"
[ -f "$SRC/Cargo.toml" ] || { echo "DeskDive source not found at $SRC (set DESKDIVE_SRC)"; exit 1; }

mkdir -p "$DIR/bin"
cargo build --release --locked --manifest-path "$SRC/Cargo.toml" --target-dir "$DIR/build/deskdive-target"
cp "$DIR/build/deskdive-target/release/deskdive" "$DIR/bin/deskdive"
codesign --force --sign - --identifier com.festomanolo.speedx.deskdive "$DIR/bin/deskdive"
swiftc -O "$DIR/scripts/ocr.swift" -o "$DIR/bin/laya-ocr"
echo "Built bin/deskdive and bin/laya-ocr"
