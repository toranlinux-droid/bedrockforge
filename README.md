<p align="center"><img src="assets/logo.png" width="140" alt="BedrockForge Logo"></p>

# BedrockForge (v37.0)

> **Status Notice (Beta):** BedrockForge is currently in **Beta** (v20.0+). All releases prior to **v20.0** were **Alpha** builds. Expect active feature development and occasional rough edges as we work toward v37+.

Cross-platform desktop, headless, and Docker control panel for Minecraft Bedrock Dedicated Servers—built for ChromeOS, Arch Linux, Debian/Ubuntu, Fedora, and Windows.

<p align="center"><img src="assets/preview.png" width="760" alt="BedrockForge v31.0 Dashboard"></p>

## Highlights
- **Multi-Server & Docker Ready:** Manage isolated server instances with automatic port allocation, crash watchdog recovery, or deploy via `docker compose -f docker/docker-compose.yml up -d --build`.
- **Built-In Mod Hub & Add-On Importer:** One-click install for 8 server-side mods (Furniture, VeinMiner, TreeCapitator, Death Graves, Land Claims, Health Bar, 1-Player Sleep, Auto-Smelt) plus `.mcaddon` / `.mcpack` import.
- **PIN-Protected Web Panel & Headless Mode:** Run `./bedrockforge --headless` or toggle the browser dashboard on port `8080`.
- **Live Radar, Access Manager & 24 Languages:** Track player coordinates, manage allowlists/permissions, and switch across 36 languages and 10 themes.

## Quick Start
- **Linux / ChromeOS:** `./scripts/install.sh && ./scripts/launch.sh`
- **Windows:** `.\scripts\install.ps1; .\scripts\launch.bat`
- **Docker:** `docker compose -f docker/docker-compose.yml up -d --build`

## v36.1 Update — Pterodactyl File Manager & Bug Fixes

- Add a Pterodactyl-style **Files** tab in both the Desktop GUI and Web Panel with folder navigation, inline text editor, file/folder creation, upload, download, rename, and delete.
- Remove experimental Go preview bloat and restore pure Python/Docker/Shell codebase.
- Fix Bedrock engine update API endpoint (`net-secondary.web.minecraft-services.net`) and `MCXboxBroadcast/Broadcaster` release URL.
- Fix `scripts/launch.sh` to cleanly restart and detach the GUI in the background.
