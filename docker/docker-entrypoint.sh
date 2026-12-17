#!/usr/bin/env bash
set -e

mkdir -p /root/mcserver /root/xbox /root/bedrockforge_servers

if [ ! -f /root/mcserver/bedrock_server ]; then
    echo "=== Downloading Latest Bedrock Dedicated Server ==="
    URL=$(python3 -c 'import urllib.request, json, base64; api=base64.b64decode("aHR0cHM6Ly9uZXQtc2Vjb25kYXJ5LndlYi5taW5lY3JhZnQtc2VydmljZXMubmV0L2FwaS92MS4wL2Rvd25sb2FkL2xpbmtz").decode(); d=json.loads(urllib.request.urlopen(api).read()); print([x["downloadUrl"] for x in d["result"]["links"] if x["downloadType"]=="serverBedrockLinux"][0])')
    curl -fL -A "Mozilla/5.0" "$URL" -o /tmp/bds.zip
    unzip -oq /tmp/bds.zip -d /root/mcserver
    rm -f /tmp/bds.zip
    chmod +x /root/mcserver/bedrock_server
fi

if [ ! -f /root/xbox/MCXboxBroadcastStandalone.jar ]; then
    echo "=== Downloading MCXboxBroadcast ==="
    XB_URL=$(python3 -c 'import urllib.request, json, base64; req=urllib.request.Request(base64.b64decode("aHR0cHM6Ly9hcGkuZ2l0aHViLmNvbS9yZXBvcy9ydG01MTYvTUNYYm94QnJvYWRjYXN0L3JlbGVhc2VzL2xhdGVzdA==").decode(), headers={"User-Agent":"Mozilla/5.0"}); d=json.loads(urllib.request.urlopen(req).read()); print([a["browser_download_url"] for a in d["assets"] if a["name"]=="MCXboxBroadcastStandalone.jar"][0])')
    curl -fL -A "Mozilla/5.0" "$XB_URL" -o /root/xbox/MCXboxBroadcastStandalone.jar
fi

export BEDROCKFORGE_HOME="${BEDROCKFORGE_HOME:-/root/mcserver}"
export BEDROCKFORGE_SERVERS="${BEDROCKFORGE_SERVERS:-/root/bedrockforge_servers}"
export BEDROCKFORGE_XBOX_DIR="${BEDROCKFORGE_XBOX_DIR:-/root/xbox}"
export BEDROCKFORGE_HOST="${BEDROCKFORGE_HOST:-0.0.0.0}"

exec python3 /app/gui.py --headless "$@"
