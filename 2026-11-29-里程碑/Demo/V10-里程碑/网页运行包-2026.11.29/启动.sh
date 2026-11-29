#!/usr/bin/env bash
cd "$(dirname "$0")"
PORT="${1:-8765}"
echo "启动：http://127.0.0.1:$PORT/"
python3 网页服务.py "$PORT"
