use axum::{
    body::Body,
    extract::Request,
    http::{header, StatusCode},
    middleware::Next,
    response::{Html, IntoResponse, Response},
    Json,
};
use serde::Deserialize;
use serde_json::json;

const LOGIN_HTML: &str = r#"<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>VoxelPanel Login</title>
<style>body{margin:0;background:#06080d;color:#e2e8f0;font:14px system-ui,sans-serif;display:flex;align-items:center;justify-content:center;height:100vh}
.box{background:#101622;border:1px solid #1e293b;border-radius:18px;padding:28px;width:360px;max-width:92vw;text-align:center;box-shadow:0 20px 50px rgba(0,0,0,.6)}
h1{margin:0 0 6px;font-size:18px;color:#00f5d4;letter-spacing:.6px}p{margin:0 0 18px;color:#94a3b8;font-size:12.5px}
input{width:100%;box-sizing:border-box;background:#06080d;color:#fff;border:1px solid #1e293b;border-radius:12px;padding:10px 14px;font:14px ui-monospace,monospace;text-align:center;margin-bottom:12px;outline:none}
input:focus{border-color:#00f5d4}button{width:100%;border:0;border-radius:99px;padding:10px;background:#00f5d4;color:#050507;font-weight:800;cursor:pointer}
#err{color:#f43f5e;font-size:12px;margin-top:10px;min-height:16px}</style></head>
<body><div class="box"><h1>VOXELPANEL</h1><p>Enter your server PIN or access token</p>
<input id="pin" type="password" placeholder="••••••••" onkeydown="if(event.key==='Enter')login()">
<button onclick="login()">Unlock Panel</button><div id="err"></div></div>
<script>async function login(){const r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pin:document.getElementById('pin').value})});if(r.ok)location.reload();else document.getElementById('err').textContent='Invalid PIN or token';}</script></body></html>"#;

#[derive(Deserialize)]
pub struct LoginReq {
    pub pin: String,
}

pub fn configured_pin() -> Option<String> {
    std::env::var("VOXELPANEL_PIN")
        .ok()
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
}

pub async fn api_login(Json(body): Json<LoginReq>) -> Response {
    let Some(expected) = configured_pin() else {
        return Json(json!({ "ok": true })).into_response();
    };
    if body.pin.trim() == expected {
        let cookie = format!("vp_auth={expected}; Path=/; HttpOnly; SameSite=Lax; Max-Age=604800");
        ([(header::SET_COOKIE, cookie)], Json(json!({ "ok": true }))).into_response()
    } else {
        (StatusCode::UNAUTHORIZED, Json(json!({ "error": "Invalid PIN" }))).into_response()
    }
}

pub async fn guard(req: Request<Body>, next: Next) -> Response {
    let Some(expected) = configured_pin() else {
        return next.run(req).await;
    };
    let path = req.uri().path();
    if path == "/api/login" || path == "/logo.png" {
        return next.run(req).await;
    }
    let authed = req
        .headers()
        .get(header::COOKIE)
        .and_then(|v| v.to_str().ok())
        .map(|c| c.split(';').any(|p| p.trim() == format!("vp_auth={expected}")))
        .unwrap_or(false);

    if authed {
        next.run(req).await
    } else if path.starts_with("/api/") {
        (StatusCode::UNAUTHORIZED, Json(json!({ "error": "Unauthorized" }))).into_response()
    } else {
        Html(LOGIN_HTML).into_response()
    }
}
