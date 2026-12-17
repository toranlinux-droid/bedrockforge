#!/usr/bin/env bash
set -e
APP_DIR="${HOME}/mcserver"
[ -f "${APP_DIR}/gui.py" ] || { echo "Not installed" >&2; exit 1; }
pkill -f "python3.*gui.py" 2>/dev/null || true
sleep 0.3
nohup env DISPLAY="${DISPLAY:-:0}" python3 "${APP_DIR}/gui.py" "$@" >/dev/null 2>&1 &
disown || true
echo "BedrockForge v36.1 launched."
