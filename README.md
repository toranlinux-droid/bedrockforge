<p align="center"><img src="assets/logo.png" width="140" alt="BedrockForge Logo"></p>

# BedrockForge (v36.0)

Cross-platform desktop, headless, and Docker control panel for Minecraft Bedrock Dedicated Servers—built for ChromeOS, Arch Linux, Debian/Ubuntu, Fedora, and Windows.

<p align="center"><img src="assets/preview.png" width="760" alt="BedrockForge v31.0 Dashboard"></p>

## Highlights
- **Multi-Server & Docker Ready:** Manage isolated server instances with automatic port allocation, crash watchdog recovery, or deploy via `docker compose -f docker/docker-compose.yml up -d --build`.
- **Built-In Mod Hub & Add-On Importer:** One-click install for 8 server-side mods (Furniture, VeinMiner, TreeCapitator, Death Graves, Land Claims, Health Bar, 1-Player Sleep, Auto-Smelt) plus `.mcaddon` / `.mcpack` import.
- **PIN-Protected Web Panel & Headless Mode:** Run `python3 gui.py --headless` or toggle the browser dashboard on port `8080`.
- **Live Radar, Access Manager & 24 Languages:** Track player coordinates, manage allowlists/permissions, and switch across 36 languages and 10 themes.

## Quick Start
- **Linux / ChromeOS:** `./scripts/install.sh && ./scripts/launch.sh`
- **Windows:** `.\scripts\install.ps1; .\scripts\launch.bat`
- **Docker:** `docker compose -f docker/docker-compose.yml up -d --build`

## v36.0 bug-fix update
- Fix server-instance path handling and prevent symlinked instances from escaping the configured server directory.
- Correct the Bedrock engine update endpoint, preserve update backups, and clean temporary files.
- Repair Docker paths, persistent server volumes, port configuration, and installer behavior.
- Fix Xbox Broadcast downloads and prevent duplicate desktop launches.

## Go v37 dashboard preview
The Go preview includes Bedrock engine installation and updates, server status and controls, settings, allowlist management, and offline world backups. The Python desktop app remains separate.

Install Go 1.24 or newer, then run `BEDROCKFORGE_HOME="$HOME/mcserver" go run ./cmd/bedrockforge`. The dashboard prints a PIN in the terminal. Engine updates require the server to be stopped and back up worlds first.
