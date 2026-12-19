<p align="center"><img src="assets/logo.png" width="140" alt="VoxelPanel Logo"></p>

# VoxelPanel (v42.0)

> **Status Notice (Beta):** VoxelPanel (formerly BedrockForge) is currently in **Beta** (`v20.0+`). All releases prior to **`v20.0`** were **Alpha** builds. Expect active feature development and occasional rough edges as we continue expanding multi-edition support.

High-speed, compile-time-safe **Rust** control panel with a native desktop window (`tao` + `wry` WebKitGTK) and unified embedded Web UI for **Minecraft Bedrock & Java Edition** Dedicated Servers—built for ChromeOS, Arch Linux, Debian/Ubuntu, Fedora, Windows, and Docker.

<p align="center"><img src="assets/preview.png" width="760" alt="VoxelPanel Dashboard"></p>

## Highlights
- **Dual Bedrock + Java Edition Support:** Run and manage **Bedrock Dedicated Servers** (`UDP 19132`) alongside **Java Edition (PaperMC)** servers (`TCP 25565`) from one unified interface with automatic port allocation, JVM RAM sliders, and edition-aware commands.
- **Unified Rust Core + Native Desktop Window:** Written in Rust (`tokio` + `axum` + `wry`) for instant startup, low RAM usage, and compile-time safety—opening as a standalone native desktop window by default or running with `--headless` on servers and Docker.
- **Pterodactyl-Style File Manager:** Browse server directories with pagination, edit configs inline in a modal editor, create files/folders, upload packs/jars, rename, and delete safely inside the active server root.
- **Multi-Instance Manager, Backups & Engine Updates:** Run multiple isolated servers simultaneously, create/restore/download `.zip` world snapshots, recover from crashes automatically via the Watchdog, and update Bedrock or PaperMC engines with one click.
- **Built-In Mod Hub, Add-Ons & Plugins:** One-click install for 8 server-side Bedrock packs (Furniture, VeinMiner, TreeCapitator, Death Graves, Land Claims, Health Bar, 1-Player Sleep, Auto-Smelt) plus `.mcaddon`, `.mcpack`, and Java `.jar` plugin uploads.
- **2-Way Discord Bridge & 24 Languages:** Relay chat and run remote `!cmd` commands from Discord, and switch across 5 dark themes and 24 languages live.

## Quick Start
- **Linux / ChromeOS:** `./scripts/install.sh && ~/mcserver/launch.sh`
- **Headless / Server Mode:** `~/mcserver/voxelpanel --headless` (listens on `0.0.0.0:8080`)
- **Docker:** `docker compose -f docker/docker-compose.yml up -d --build`

## Release History Highlights
- **v42.0 (Beta):** Rebranded from BedrockForge to **VoxelPanel**; overhauled UI with custom themed modals, non-blocking toast notifications, live online player action cards, and edition-aware controls.
- **v40.0–v41.0 (Beta):** Added **Java Edition (PaperMC)** server support, JVM Max RAM slider, automatic Bedrock/Java command translation, and background Discord/Auto-Backup workers.
- **v37.0–v39.0 (Beta):** Full rewrite in **Rust** with native WebKitGTK desktop window, concurrent multi-instance server runner, and Pterodactyl-style File Manager.
- **v20.0–v36.4 (Beta) & v1–v19 (Alpha):** Legacy Python/Tkinter builds.
