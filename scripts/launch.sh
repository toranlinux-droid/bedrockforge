#!/usr/bin/env bash
set -e

APP_DIR="${HOME}/mcserver"
if [ ! -x "${APP_DIR}/bedrockforge" ]; then
    echo "BedrockForge is not installed at ${APP_DIR}/bedrockforge" >&2
    exit 1
fi

pkill -9 -x bedrockforge 2>/dev/null || true
pkill -f "python3.*gui.py" 2>/dev/null || true
sleep 0.2

nohup "${APP_DIR}/bedrockforge" "$@" >/dev/null 2>&1 &
disown || true
echo "BedrockForge v37.0 launched in background."
