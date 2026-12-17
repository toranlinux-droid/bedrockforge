#!/usr/bin/env bash
set -e

APP_DIR="${HOME}/mcserver"
if [ ! -f "${APP_DIR}/gui.py" ]; then
    echo "BedrockForge is not installed at ${APP_DIR}/gui.py" >&2
    exit 1
fi

if ! command -v flock >/dev/null 2>&1; then
    echo "BedrockForge launch protection requires flock." >&2
    exit 1
fi

PID_FILE="${XDG_RUNTIME_DIR:-/tmp}/bedrockforge-${UID:-$(id -u)}.pid"
exec 9>"${PID_FILE}"
if ! flock -n 9; then
    echo "BedrockForge is already running." >&2
    exit 1
fi
echo "$$" >&9

DISPLAY="${DISPLAY:-:0}" python3 "${APP_DIR}/gui.py"
