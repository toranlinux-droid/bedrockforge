use crate::{files, server::ServerState};
use axum::{
    extract::{Multipart, State},
    http::header,
    response::IntoResponse,
    Json,
};
use serde::Deserialize;
use serde_json::{json, Value};
use std::{fs, path::Path, sync::Arc};

const LOGO_PNG: &[u8] = include_bytes!("../assets/logo.png");

#[derive(Deserialize)]
pub struct RenameReq { pub old_rel: String, pub new_rel: String }

#[derive(Deserialize)]
pub struct ModReq { pub folder: String }

#[derive(Deserialize)]
pub struct FileReq { pub file: String }

pub async fn logo_png() -> impl IntoResponse {
    ([(header::CONTENT_TYPE, "image/png")], LOGO_PNG)
}

pub async fn api_files_rename(State(st): State<Arc<ServerState>>, Json(b): Json<RenameReq>) -> Json<Value> {
    let dir = st.active_dir().await;
    match files::rename_entry(&dir, &b.old_rel, &b.new_rel) {
        Ok(()) => Json(json!({ "ok": true })),
        Err(e) => Json(json!({ "error": e })),
    }
}

pub async fn api_files_upload(State(st): State<Arc<ServerState>>, mut mp: Multipart) -> Json<Value> {
    let dir = st.active_dir().await;
    let mut cwd = String::new();
    let mut saved = Vec::new();
    while let Ok(Some(field)) = mp.next_field().await {
        let name = field.name().unwrap_or("").to_string();
        if name == "cwd" {
            cwd = field.text().await.unwrap_or_default();
        } else if let Some(fname) = field.file_name().map(|s| s.to_string()) {
            if let Ok(bytes) = field.bytes().await {
                let rel = if cwd.is_empty() { fname.clone() } else { format!("{cwd}/{fname}") };
                if let Ok(dst) = files::safe_path(&dir, &rel) {
                    if fs::write(&dst, &bytes).is_ok() {
                        saved.push(fname);
                    }
                }
            }
        }
    }
    Json(json!({ "ok": true, "saved": saved }))
}

fn copy_dir_all(src: &Path, dst: &Path) -> std::io::Result<()> {
    fs::create_dir_all(dst)?;
    for entry in fs::read_dir(src)? {
        let entry = entry?;
        let ty = entry.file_type()?;
        if ty.is_dir() {
            copy_dir_all(&entry.path(), &dst.join(entry.file_name()))?;
        } else {
            fs::copy(entry.path(), dst.join(entry.file_name()))?;
        }
    }
    Ok(())
}

pub async fn api_mods_list(State(st): State<Arc<ServerState>>) -> Json<Value> {
    let dir = st.active_dir().await;
    let mods = [
        ("Furniture Pack", "bf_furniture"), ("VeinMiner", "bf_veinminer"),
        ("TreeCapitator", "bf_treecap"), ("Death Graves", "bf_deathgraves"),
        ("Land Claims", "bf_claims"), ("Health Bar", "bf_healthbar"),
        ("1-Player Sleep", "bf_1psleep"), ("Auto-Smelt", "bf_autosmelt"),
    ];
    let list: Vec<Value> = mods.iter().map(|(lbl, fld)| {
        let installed = dir.join("behavior_packs").join(fld).is_dir();
        json!({ "label": lbl, "folder": fld, "installed": installed })
    }).collect();
    Json(json!(list))
}

pub async fn api_mods_install(State(st): State<Arc<ServerState>>, Json(b): Json<ModReq>) -> Json<Value> {
    let dir = st.active_dir().await;
    let src = st.home_dir.join("addons").join("builtin_mods").join(&b.folder);
    if !src.is_dir() {
        return Json(json!({ "error": format!("Mod files not found at {}", src.display()) }));
    }
    let dst = dir.join("behavior_packs").join(&b.folder);
    match copy_dir_all(&src, &dst) {
        Ok(()) => Json(json!({ "message": format!("Installed {} into behavior_packs/", b.folder) })),
        Err(e) => Json(json!({ "error": e.to_string() })),
    }
}

pub async fn api_net_info() -> Json<Value> {
    let lan_ip = std::net::UdpSocket::bind("0.0.0.0:0")
        .and_then(|s| { s.connect("8.8.8.8:80")?; s.local_addr() })
        .map(|a| a.ip().to_string())
        .unwrap_or_else(|_| "127.0.0.1".into());
    Json(json!({ "lan_ip": lan_ip }))
}

pub async fn api_backup_delete(State(st): State<Arc<ServerState>>, Json(b): Json<FileReq>) -> Json<Value> {
    let dir = st.active_dir().await;
    match files::delete_entry(&dir.join("backups"), &b.file) {
        Ok(()) => Json(json!({ "ok": true })),
        Err(e) => Json(json!({ "error": e })),
    }
}

pub async fn api_backup_restore(State(st): State<Arc<ServerState>>, Json(b): Json<FileReq>) -> Json<Value> {
    if st.is_active_running().await {
        let _ = st.stop_server().await;
    }
    let dir = st.active_dir().await;
    match files::restore_backup(&dir, &b.file) {
        Ok(msg) => {
            st.push_log(format!("[Backup] {msg}")).await;
            Json(json!({ "message": msg }))
        }
        Err(e) => Json(json!({ "error": e })),
    }
}

pub async fn api_discord_test(State(st): State<Arc<ServerState>>) -> Json<Value> {
    let hook = st.cfg.read().await.discord_webhook.clone();
    match crate::discord::send_webhook(&hook, "✅ **VoxelPanel v38.1** Discord Webhook connected!").await {
        Ok(()) => Json(json!({ "message": "Test message sent to Discord!" })),
        Err(e) => Json(json!({ "error": e })),
    }
}

#[derive(Deserialize)]
pub struct CreateInstReq { pub name: String, pub gamemode: String, pub difficulty: String, #[serde(default)] pub edition: String, #[serde(default)] pub software: String }

pub async fn api_instance_create(State(st): State<Arc<ServerState>>, Json(b): Json<CreateInstReq>) -> Json<Value> {
    let is_java = b.edition == "java";
    let sw = if b.software.is_empty() { if is_java { "paper".into() } else { "bds".into() } } else { b.software.clone() };
    let res = if is_java {
        st.create_java_instance(&b.name, &b.gamemode, &b.difficulty)
    } else {
        st.create_instance(&b.name, &b.gamemode, &b.difficulty)
    };
    match res {
        Ok(clean) => {
            let dir = st.resolve_instance_dir(&clean);
            let _ = fs::write(dir.join("voxelpanel.json"), json!({"edition": if is_java {"java"} else {"bedrock"}, "software": sw}).to_string());
            if sw != "bds" || !dir.join("bedrock_server").is_file() {
                if sw == "pmmp" { let _ = fs::remove_file(dir.join("bedrock_server")); }
                if let Err(e) = crate::engines::install_software(&dir, &sw).await {
                    return Json(json!({ "error": format!("Created folder but download failed: {e}") }));
                }
            }
            *st.current_instance.write().await = clean.clone();
            st.cfg.write().await.instance = clean.clone();
            st.save_cfg().await;
            Json(json!({ "ok": true, "instance": clean, "instances": st.list_instances() }))
        }
        Err(e) => Json(json!({ "error": e })),
    }
}

pub async fn api_engine_java(State(st): State<Arc<ServerState>>) -> Json<Value> {
    if st.is_active_running().await {
        return Json(json!({ "error": "Stop the server before updating PaperMC server.jar" }));
    }
    let dir = st.active_dir().await;
    let sw = ServerState::detect_software(&dir);
    match crate::engines::install_software(&dir, &sw).await {
        Ok(msg) => Json(json!({ "message": msg })),
        Err(e) => Json(json!({ "error": e })),
    }
}

pub async fn api_mods_geyser(State(st): State<Arc<ServerState>>) -> Json<Value> {
    let dir = st.active_dir().await;
    if ServerState::detect_edition(&dir) != "java" {
        return Json(json!({ "error": "GeyserMC + Floodgate is for Java (PaperMC / Purpur) servers" }));
    }
    match crate::engines::install_geyser_crossplay(&dir).await {
        Ok(msg) => Json(json!({ "message": msg })),
        Err(e) => Json(json!({ "error": e })),
    }
}
