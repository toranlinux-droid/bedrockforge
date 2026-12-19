#!/usr/bin/env bash
set -e

APP_DIR="${HOME}/voxelpanel/bin"
if [ ! -x "${APP_DIR}/voxelpanel" ]; then
    echo "VoxelPanel is not installed at ${APP_DIR}/voxelpanel" >&2
    exit 1
fi

pkill -9 -x voxelpanel 2>/dev/null || true
pkill -f "python3.*gui.py" 2>/dev/null || true
sleep 0.2

nohup "${APP_DIR}/voxelpanel" "$@" >/dev/null 2>&1 &
disown || true
echo "VoxelPanel v44.0 launched in background."
