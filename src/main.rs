mod auth;
mod tunnel;
mod engines;
mod discord;
mod api_extra;
mod files;
mod server;

use axum::{
    extract::{Query, State},
    http::{header, StatusCode},
    response::{Html, IntoResponse},
    routing::{get, post},
    Json, Router,
};
use serde::Deserialize;
use serde_json::{json, Value};
use server::ServerState;
use std::{collections::BTreeMap, sync::Arc};

const UI_HTML: &str = include_str!("ui.html");
const APP_JS: &str = include_str!("app.js");
async fn app_js() -> impl IntoResponse { ([(header::CONTENT_TYPE, "application/javascript; charset=utf-8")], APP_JS) }

#[derive(Deserialize)]
struct SinceQ { since: Option<u64> }

#[derive(Deserialize)]
struct PathQ { path: Option<String>, file: Option<String> }

#[derive(Deserialize)]
struct CmdReq { cmd: String }

#[derive(Deserialize)]
struct NameReq { name: String }

#[derive(Deserialize)]
struct WriteReq { path: String, content: String }

#[derive(Deserialize)]
struct PathReq { path: String }

async fn index() -> Html<&'static str> { Html(UI_HTML) }

async fn api_init(State(st): State<Arc<ServerState>>) -> Json<Value> {
    let cfg = st.cfg.read().await.clone();
    let hostname = std::env::var("VOXELPANEL_HOSTNAME").unwrap_or_default();
    let game_port = std::env::var("VOXELPANEL_GAME_PORT").unwrap_or_default();
    let max_ram = std::env::var("VOXELPANEL_MAX_RAM").ok().and_then(|v| v.parse::<u64>().ok()).unwrap_or(12288);
    Json(json!({
        "cfg": cfg,
        "instances": st.list_instances(),
        "host": { "hostname": hostname, "game_port": game_port, "max_ram": max_ram, "pin_enabled": auth::configured_pin().is_some() }
    }))
}

async fn api_status(State(st): State<Arc<ServerState>>) -> Json<Value> {
    Json(json!(st.status().await))
}

async fn api_logs(State(st): State<Arc<ServerState>>, Query(q): Query<SinceQ>) -> Json<Value> {
    let (lines, next) = st.logs_since(q.since.unwrap_or(0)).await;
    Json(json!({ "lines": lines, "next": next }))
}

async fn api_start(State(st): State<Arc<ServerState>>) -> Json<Value> {
    match st.start_server().await {
        Ok(()) => Json(json!({ "ok": true })),
        Err(e) => Json(json!({ "error": e })),
    }
}

async fn api_stop(State(st): State<Arc<ServerState>>) -> Json<Value> {
    match st.stop_server().await {
        Ok(()) => Json(json!({ "ok": true })),
        Err(e) => Json(json!({ "error": e })),
    }
}

async fn api_cmd(State(st): State<Arc<ServerState>>, Json(body): Json<CmdReq>) -> Json<Value> {
    match st.send_cmd(&body.cmd).await {
        Ok(()) => Json(json!({ "ok": true })),
        Err(e) => Json(json!({ "error": e })),
    }
}

async fn api_get_props(State(st): State<Arc<ServerState>>) -> Json<Value> {
    let dir = st.active_dir().await;
    Json(json!(ServerState::read_props(&dir)))
}

async fn api_set_props(State(st): State<Arc<ServerState>>, Json(updates): Json<BTreeMap<String, String>>) -> Json<Value> {
    let dir = st.active_dir().await;
    match ServerState::write_props(&dir, &updates) {
        Ok(()) => Json(json!({ "ok": true })),
        Err(e) => Json(json!({ "error": e.to_string() })),
    }
}

async fn api_save_cfg(State(st): State<Arc<ServerState>>, Json(patch): Json<Value>) -> Json<Value> {
    {
        let mut cfg = st.cfg.write().await;
        if let Some(v) = patch["watchdog"].as_bool() { cfg.watchdog = v; }
        if let Some(v) = patch["lan_broadcast"].as_bool() { cfg.lan_broadcast = v; }
        if let Some(v) = patch["discord_enabled"].as_bool() { cfg.discord_enabled = v; }
        if let Some(v) = patch["auto_backup_hours"].as_u64() { cfg.auto_backup_hours = v; }
        if let Some(v) = patch["java_ram_mb"].as_u64() { cfg.java_ram_mb = v.max(512); }
        if let Some(v) = patch["discord_webhook"].as_str() { cfg.discord_webhook = v.into(); }
        if let Some(v) = patch["discord_token"].as_str() { cfg.discord_token = v.into(); }
        if let Some(v) = patch["discord_channel"].as_str() { cfg.discord_channel = v.into(); }
        if let Some(v) = patch["discord_admins"].as_str() { cfg.discord_admins = v.into(); }
        if let Some(v) = patch["theme"].as_str() { cfg.theme = v.into(); }
        if let Some(v) = patch["lang"].as_str() { cfg.lang = v.into(); }
    }
    st.save_cfg().await;
    Json(json!({ "ok": true }))
}

async fn api_switch_inst(State(st): State<Arc<ServerState>>, Json(body): Json<NameReq>) -> Json<Value> {
    *st.current_instance.write().await = body.name.clone();
    st.cfg.write().await.instance = body.name;
    st.save_cfg().await;
    Json(json!({ "ok": true }))
}

async fn api_backups(State(st): State<Arc<ServerState>>) -> Json<Value> {
    let dir = st.active_dir().await;
    Json(json!(files::list_backups(&dir)))
}

async fn api_backup_create(State(st): State<Arc<ServerState>>) -> Json<Value> {
    let dir = st.active_dir().await;
    match files::create_backup(&dir, "world") {
        Ok(name) => Json(json!({ "message": format!("Created backup {name}") })),
        Err(e) => Json(json!({ "error": e })),
    }
}

async fn api_backup_dl(State(st): State<Arc<ServerState>>, Query(q): Query<PathQ>) -> impl IntoResponse {
    let dir = st.active_dir().await;
    let fname = q.file.unwrap_or_default();
    if let Ok(fp) = files::safe_path(&dir.join("backups"), &fname) {
        if let Ok(bytes) = std::fs::read(&fp) {
            return ([(header::CONTENT_TYPE, "application/zip")], bytes).into_response();
        }
    }
    (StatusCode::NOT_FOUND, "Backup not found").into_response()
}

async fn api_engine_update(State(st): State<Arc<ServerState>>) -> Json<Value> {
    if st.is_active_running().await {
        return Json(json!({ "error": "Stop the server before updating the Bedrock engine" }));
    }
    let dir = st.active_dir().await;
    match files::update_bedrock_engine(&dir).await {
        Ok(msg) => Json(json!({ "message": msg })),
        Err(e) => Json(json!({ "error": e })),
    }
}

async fn api_files_list(State(st): State<Arc<ServerState>>, Query(q): Query<PathQ>) -> Json<Value> {
    let dir = st.active_dir().await;
    match files::list_files(&dir, &q.path.unwrap_or_default()) {
        Ok(listing) => Json(json!(listing)),
        Err(e) => Json(json!({ "error": e })),
    }
}

async fn api_files_read(State(st): State<Arc<ServerState>>, Query(q): Query<PathQ>) -> Json<Value> {
    let dir = st.active_dir().await;
    match files::read_text_file(&dir, &q.path.unwrap_or_default()) {
        Ok(content) => Json(json!({ "content": content })),
        Err(e) => Json(json!({ "error": e })),
    }
}

async fn api_files_write(State(st): State<Arc<ServerState>>, Json(body): Json<WriteReq>) -> Json<Value> {
    let dir = st.active_dir().await;
    match files::write_text_file(&dir, &body.path, &body.content) {
        Ok(()) => Json(json!({ "ok": true })),
        Err(e) => Json(json!({ "error": e })),
    }
}

async fn api_files_mkdir(State(st): State<Arc<ServerState>>, Json(body): Json<PathReq>) -> Json<Value> {
    let dir = st.active_dir().await;
    match files::make_dir(&dir, &body.path) {
        Ok(()) => Json(json!({ "ok": true })),
        Err(e) => Json(json!({ "error": e })),
    }
}

async fn api_files_delete(State(st): State<Arc<ServerState>>, Json(body): Json<PathReq>) -> Json<Value> {
    let dir = st.active_dir().await;
    match files::delete_entry(&dir, &body.path) {
        Ok(()) => Json(json!({ "ok": true })),
        Err(e) => Json(json!({ "error": e })),
    }
}


async fn api_tunnel_status(axum::Extension(ts): axum::Extension<Arc<tunnel::TunnelState>>) -> Json<Value> {
    Json(json!(ts.status().await))
}
async fn api_tunnel_start(axum::Extension(ts): axum::Extension<Arc<tunnel::TunnelState>>) -> Json<Value> {
    match ts.start().await {
        Ok(()) => Json(json!({ "ok": true })),
        Err(e) => Json(json!({ "error": e })),
    }
}
async fn api_tunnel_stop(axum::Extension(ts): axum::Extension<Arc<tunnel::TunnelState>>) -> Json<Value> {
    match ts.stop().await {
        Ok(()) => Json(json!({ "ok": true })),
        Err(e) => Json(json!({ "error": e })),
    }
}

fn main() {
    let st = ServerState::new();
    let ts = tunnel::TunnelState::new();
    let headless = std::env::args().any(|a| a == "--headless");
    let host = std::env::var("VOXELPANEL_HOST").unwrap_or_else(|_| if headless { "0.0.0.0".into() } else { "127.0.0.1".into() });
    let port = std::env::var("VOXELPANEL_PORT").unwrap_or_else(|_| "8080".into());
    let addr = format!("{host}:{port}");
    let url = format!("http://127.0.0.1:{port}");

    let addr_clone = addr.clone();
    std::thread::spawn(move || {
        let rt = tokio::runtime::Runtime::new().expect("Failed to create Tokio runtime");
        rt.block_on(async move {
            discord::spawn_background_workers(st.clone());
            let app = Router::new()
                .route("/", get(index))
                .route("/app.js", get(app_js))
                .route("/logo.png", get(api_extra::logo_png))
                .route("/api/login", post(auth::api_login))
                .route("/api/init", get(api_init))
                .route("/api/status", get(api_status))
                .route("/api/logs", get(api_logs))
                .route("/api/start", post(api_start))
                .route("/api/stop", post(api_stop))
                .route("/api/cmd", post(api_cmd))
                .route("/api/props", get(api_get_props).post(api_set_props))
                .route("/api/cfg", post(api_save_cfg))
                .route("/api/instance", post(api_switch_inst))
                .route("/api/instance/create", post(api_extra::api_instance_create))
                .route("/api/backups", get(api_backups))
                .route("/api/backups/create", post(api_backup_create))
                .route("/api/backups/dl", get(api_backup_dl))
                .route("/api/backups/restore", post(api_extra::api_backup_restore))
                .route("/api/backups/delete", post(api_extra::api_backup_delete))
                .route("/api/discord/test", post(api_extra::api_discord_test))
                .route("/api/engine/update", post(api_engine_update))
                .route("/api/engine/java", post(api_extra::api_engine_java))
                .route("/api/files/list", get(api_files_list))
                .route("/api/files/read", get(api_files_read))
                .route("/api/files/write", post(api_files_write))
                .route("/api/files/mkdir", post(api_files_mkdir))
                .route("/api/files/rename", post(api_extra::api_files_rename))
                .route("/api/files/upload", post(api_extra::api_files_upload))
                .route("/api/files/delete", post(api_files_delete))
                .route("/api/mods", get(api_extra::api_mods_list))
                .route("/api/mods/install", post(api_extra::api_mods_install))
                .route("/api/mods/geyser", post(api_extra::api_mods_geyser))
                .route("/api/net", get(api_extra::api_net_info))
                .route("/api/tunnel/status", get(api_tunnel_status))
                .route("/api/tunnel/start", post(api_tunnel_start))
                .route("/api/tunnel/stop", post(api_tunnel_stop))
                .with_state(st)
                .layer(axum::Extension(ts))
                .layer(axum::middleware::from_fn(auth::guard));

            let listener = tokio::net::TcpListener::bind(&addr_clone).await.expect("Failed to bind port");
            println!("VoxelPanel v47.0.0-beta running on http://{addr_clone}");
            axum::serve(listener, app).await.unwrap();
        });
    });

    #[cfg(feature = "desktop")]
    if !headless {
        use tao::{
            dpi::LogicalSize,
            event::{Event, WindowEvent},
            event_loop::{ControlFlow, EventLoop},
            window::WindowBuilder,
        };
        use tao::platform::unix::WindowExtUnix;
        use wry::{WebViewBuilder, WebViewBuilderExtUnix};

        unsafe { std::env::set_var("WEBKIT_DISABLE_COMPOSITING_MODE", "1"); }
        std::thread::sleep(std::time::Duration::from_millis(250));
        let event_loop = EventLoop::new();
        let window = WindowBuilder::new()
            .with_title("VoxelPanel v37.0 Beta")
            .with_inner_size(LogicalSize::new(1140.0, 680.0))
            .build(&event_loop)
            .expect("Failed to create native window");

        let vbox = window.default_vbox().expect("Missing GTK vbox");
        let _webview = WebViewBuilder::new()
            .with_url(&url)
            .build_gtk(vbox)
            .expect("Failed to create WebView");

        event_loop.run(move |event, _, control_flow| {
            *control_flow = ControlFlow::Wait;
            if let Event::WindowEvent { event: WindowEvent::CloseRequested, .. } = event {
                *control_flow = ControlFlow::Exit;
            }
        });
    }

    loop {
        std::thread::sleep(std::time::Duration::from_secs(3600));
    }
}
