#!/usr/bin/env bash
set -e

APP_DIR="${HOME}/voxelpanel/bin"
if [ ! -x "${APP_DIR}/voxelpanel" ]; then
    echo "VoxelPanel is not installed at ${APP_DIR}/voxelpanel" >&2
    exit 1
fi

pkill -9 -x voxelpanel 2>/dev/null || true
sleep 0.2

export GDK_BACKEND=x11
export WEBKIT_DISABLE_COMPOSITING_MODE=1
nohup "${APP_DIR}/voxelpanel" "$@" >/dev/null 2>&1 &
disown || true
echo "VoxelPanel v46.0 launched in background."
