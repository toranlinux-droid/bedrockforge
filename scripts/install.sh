#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

echo "=== Detecting OS & Installing Dependencies ==="
if command -v pacman >/dev/null 2>&1; then
    echo "[OS] Arch Linux detected"
    sudo pacman -Sy --noconfirm --needed rust cargo jre21-openjdk-headless curl unzip screen
elif command -v apt-get >/dev/null 2>&1; then
    echo "[OS] Debian / Ubuntu / ChromeOS detected"
    sudo apt-get update
    sudo apt-get install -y rustc cargo libwebkit2gtk-4.1-dev openjdk-21-jre-headless curl unzip screen
elif command -v dnf >/dev/null 2>&1; then
    echo "[OS] Fedora / RHEL detected"
    sudo dnf install -y rust cargo java-21-openjdk-headless curl unzip screen
else
    echo "Unsupported package manager. Install rustc, cargo, Java 21, curl, and unzip manually."
fi

echo "=== Building BedrockForge v37.0 Rust Binary ==="
cd "${ROOT_DIR}"
cargo build --release

pkill -9 -x bedrockforge 2>/dev/null || true
mkdir -p ~/mcserver ~/xbox
rm -f ~/mcserver/gui.py ~/mcserver/requirements.txt
cp "${ROOT_DIR}/target/release/bedrockforge" ~/mcserver/bedrockforge
cp "${SCRIPT_DIR}/launch.sh" ~/mcserver/launch.sh
mkdir -p ~/mcserver/addons
cp -a "${ROOT_DIR}/addons/." ~/mcserver/addons/
chmod +x ~/mcserver/bedrockforge ~/mcserver/launch.sh

echo "=== Downloading Latest Minecraft Bedrock Server ==="
if [ ! -f ~/mcserver/bedrock_server ]; then
    URL=$(curl -fsSL -A "Mozilla/5.0" "https://minecraft-services.net" | python3 -c 'import sys, json; d=json.load(sys.stdin); print([x["downloadUrl"] for x in d["result"]["links"] if x["downloadType"]=="serverBedrockLinux"][0])')
    curl -fL -A "Mozilla/5.0" "$URL" -o ~/mcserver/bds.zip
    unzip -oq ~/mcserver/bds.zip -d ~/mcserver
    rm -f ~/mcserver/bds.zip
    chmod +x ~/mcserver/bedrock_server
else
    echo "[OS] Existing bedrock_server kept"
fi

echo "=== Downloading MCXboxBroadcast ==="
XB_URL=$(curl -fsSL -A "Mozilla/5.0" "https://github.com" | python3 -c 'import sys, json; d=json.load(sys.stdin); print([a["browser_download_url"] for a in d["assets"] if a["name"]=="MCXboxBroadcastStandalone.jar"][0])')
curl -fL -A "Mozilla/5.0" "$XB_URL" -o ~/xbox/MCXboxBroadcastStandalone.jar

echo "=== Done! Run: ~/mcserver/launch.sh ==="
