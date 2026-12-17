<p align="center"><img src="assets/logo.png" width="140" alt="BedrockForge Logo"></p>

# BedrockForge (v37.0)

> **Status Notice (Beta):** BedrockForge is currently in **Beta** (v20.0+). All releases prior to **v20.0** were **Alpha** builds. Expect active feature development and occasional rough edges as we work toward v37+.

High-speed, compile-time-safe **Rust** control panel with a native desktop window (`tao` + `wry` WebKitGTK) and unified embedded Web UI for Minecraft Bedrock Dedicated Servers—built for ChromeOS, Arch Linux, Debian/Ubuntu, Fedora, Windows, and Docker.

<p align="center"><img src="assets/preview.png" width="760" alt="BedrockForge Dashboard"></p>

## Highlights
- **Unified Rust Core + Native Desktop Window:** Rewritten from scratch in Rust (`tokio` + `axum` + `wry`) for instant startup, low RAM usage, and compile-time bug detection—opening as a native desktop window by default or running with `--headless` on servers and Docker.
- **Pterodactyl-Style File Manager:** Browse server directories with pagination, edit configs inline, create files/folders, upload, rename, and delete safely inside the active server root.
- **Multi-Server, Backups & Engine Updater:** Manage isolated server instances, create/download `.zip` world snapshots, recover from crashes automatically via the Watchdog, and update `bedrock_server` with one click.
- **Built-In Mod Hub & Add-Ons:** One-click install for 8 server-side packs (Furniture, VeinMiner, TreeCapitator, Death Graves, Land Claims, Health Bar, 1-Player Sleep, Auto-Smelt).
- **24 Languages & 5 Custom Themes:** Switch themes (`Cyber Teal`, `Emerald Creeper`, `Amethyst Purple`, `Crimson Nether`, `Gold Bastion`) and languages live.

## Quick Start
- **Linux / ChromeOS:** `./scripts/install.sh && ~/mcserver/launch.sh`
- **Headless / Server Mode:** `~/mcserver/bedrockforge --headless` (listens on `0.0.0.0:8080`)
- **Docker:** `docker compose -f docker/docker-compose.yml up -d --build`

## v37.0 Update — Full Rust Rewrite & Native Desktop Window

- Rewrote the backend and embedded control panel in **Rust** (`src/main.rs`, `src/server.rs`, `src/files.rs`, `src/api_extra.rs`) to eliminate runtime errors and cut memory usage.
- Added a native desktop window (`tao` + `wry` / WebKitGTK) for desktop mode while sharing the exact same UI in `--headless` and Docker modes.
- Added the paginated Pterodactyl-style **Files** tab with modal editor, upload, rename, and delete.
- Added Beta release status notice (`v20.0+` Beta, `v1–v19` Alpha).
