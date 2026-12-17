#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

echo "=== Detecting OS & Installing Dependencies ==="
if command -v pacman >/dev/null 2>&1; then
    echo "[OS] Arch Linux detected"
    sudo pacman -Sy --noconfirm --needed python tk python-pillow python-psutil jre21-openjdk-headless curl unzip screen
elif command -v apt-get >/dev/null 2>&1; then
    echo "[OS] Debian / Ubuntu / ChromeOS detected"
    sudo apt-get update
    sudo apt-get install -y python3 python3-tk python3-pil python3-psutil openjdk-21-jre-headless curl unzip screen
elif command -v dnf >/dev/null 2>&1; then
    echo "[OS] Fedora / RHEL detected"
    sudo dnf install -y python3 python3-tkinter python3-pillow python3-psutil java-21-openjdk-headless curl unzip screen
else
    echo "Unsupported package manager. Install python3, tkinter, psutil, Java 21, curl, unzip manually."
fi

mkdir -p ~/mcserver ~/xbox
cp "${ROOT_DIR}/gui.py" ~/mcserver/gui.py
cp "${SCRIPT_DIR}/launch.sh" ~/mcserver/launch.sh
cp "${ROOT_DIR}/requirements.txt" ~/mcserver/requirements.txt
mkdir -p ~/mcserver/addons
cp -a "${ROOT_DIR}/addons/." ~/mcserver/addons/
chmod +x ~/mcserver/launch.sh

echo "=== Downloading Latest Minecraft Bedrock Server ==="
if [ ! -f ~/mcserver/bedrock_server ]; then
    URL=$(python3 -c 'import urllib.request, json, base64; api=base64.b64decode("aHR0cHM6Ly9uZXQtc2Vjb25kYXJ5LndlYi5taW5lY3JhZnQtc2VydmljZXMubmV0L2FwaS92MS4wL2Rvd25sb2FkL2xpbmtz").decode(); d=json.loads(urllib.request.urlopen(api).read()); print([x["downloadUrl"] for x in d["result"]["links"] if x["downloadType"]=="serverBedrockLinux"][0])')
    curl -fL -A "Mozilla/5.0" "$URL" -o ~/mcserver/bds.zip
    unzip -oq ~/mcserver/bds.zip -d ~/mcserver
    rm -f ~/mcserver/bds.zip
    chmod +x ~/mcserver/bedrock_server
else
    echo "[OS] Existing bedrock_server kept"
fi

echo "=== Downloading MCXboxBroadcast ==="
XB_URL=$(python3 -c 'import urllib.request, json, base64; req=urllib.request.Request(base64.b64decode("aHR0cHM6Ly9hcGkuZ2l0aHViLmNvbS9yZXBvcy9ydG01MTYvTUNYYm94QnJvYWRjYXN0L3JlbGVhc2VzL2xhdGVzdA==").decode(), headers={"User-Agent":"Mozilla/5.0"}); d=json.loads(urllib.request.urlopen(req).read()); print([a["browser_download_url"] for a in d["assets"] if a["name"]=="MCXboxBroadcastStandalone.jar"][0])')
curl -fL -A "Mozilla/5.0" "$XB_URL" -o ~/xbox/MCXboxBroadcastStandalone.jar

echo "=== Done! Run: ./launch.sh ==="
