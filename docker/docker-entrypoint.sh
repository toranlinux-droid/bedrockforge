#!/usr/bin/env bash
set -euo pipefail
mkdir -p /data/mcserver /data/xbox
cp -rn /app/addons /data/mcserver/ 2>/dev/null || true
if [ ! -f /data/mcserver/bedrock_server ]; then
    URL=$(curl -fsSL -A "Mozilla/5.0" "https://minecraft-services.net" | python3 -c 'import sys, json; d=json.load(sys.stdin); print([x["downloadUrl"] for x in d["result"]["links"] if x["downloadType"]=="serverBedrockLinux"][0])' 2>/dev/null || true)
    if [ -n "${URL:-}" ]; then
        curl -fL -A "Mozilla/5.0" "$URL" -o /tmp/bds.zip && unzip -oq /tmp/bds.zip -d /data/mcserver && rm -f /tmp/bds.zip && chmod +x /data/mcserver/bedrock_server
    fi
fi
export BEDROCKFORGE_HOME=/data/mcserver
export BEDROCKFORGE_HOST=0.0.0.0
export BEDROCKFORGE_PORT=8080
exec /app/bedrockforge --headless
