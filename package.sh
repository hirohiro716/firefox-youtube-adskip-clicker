#!/bin/bash
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
XPI="$DIR/com.hirohiro716.youtube-adskip-clicker.xpi"

# 既存の xpi に追記すると削除済みファイルが残るので作り直す
rm -f "$XPI"
cd "$DIR/extension"
zip -r "$XPI" .
