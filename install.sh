#!/usr/bin/env bash
# ネイティブメッセージングホストを現在のユーザーに登録する
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
HOST="$DIR/host/yt_skip_clicker.py"
chmod +x "$HOST"

if ! command -v xdotool >/dev/null; then
  echo "xdotool が見つかりません。例: sudo apt install xdotool" >&2
fi

TARGETS=("$HOME/.mozilla/native-messaging-hosts")

for T in "${TARGETS[@]}"; do
  mkdir -p "$T"
  # パスに " や \ が含まれても壊れないよう JSON は Python で生成する
  python3 - "$HOST" > "$T/yt_skip_clicker.json" <<'EOF'
import json, sys
json.dump({
    "name": "yt_skip_clicker",
    "description": "Presses the YouTube skip button with an OS-level Enter key",
    "path": sys.argv[1],
    "type": "stdio",
    "allowed_extensions": ["youtube-skip-clicker@hirohiro716.com"],
}, sys.stdout, indent=2)
print()
EOF
  echo "登録しました: $T/yt_skip_clicker.json"
done
