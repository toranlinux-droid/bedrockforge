#!/usr/bin/env bash
set -e

APP_DIR="${HOME}/mcserver"
if [ ! -f "${APP_DIR}/gui.py" ]; then
    echo "BedrockForge is not installed at ${APP_DIR}/gui.py" >&2
    exit 1
fi

pkill -f "python3.*${APP_DIR}/gui.py" 2>/dev/null || pkill -f "python3.*gui.py" 2>/dev/null || true
sleep 0.3

nohup env DISPLAY="${DISPLAY:-:0}" python3 "${APP_DIR}/gui.py" "$@" >/dev/null 2>&1 &
disown || true
echo "BedrockForge v36.0 launched in background."
