use crate::{files, server::ServerState};
use serde_json::{json, Value};
use std::sync::Arc;
use tokio::time::{sleep, Duration};

pub async fn send_webhook(webhook: &str, text: &str) -> Result<(), String> {
    let url = webhook.trim();
    if url.is_empty() {
        return Err("Webhook URL is empty".into());
    }
    let client = reqwest::Client::new();
    let res = client
        .post(url)
        .json(&json!({ "content": text }))
        .send()
        .await
        .map_err(|e| e.to_string())?;
    if res.status().is_success() {
        Ok(())
    } else {
        Err(format!("Discord webhook HTTP {}", res.status()))
    }
}

pub fn spawn_background_workers(st: Arc<ServerState>) {
    // 1. Scheduled Auto-Backup Worker
    let st_bak = st.clone();
    tokio::spawn(async move {
        let mut elapsed_secs: u64 = 0;
        loop {
            sleep(Duration::from_secs(60)).await;
            let hrs = st_bak.cfg.read().await.auto_backup_hours;
            if hrs == 0 {
                elapsed_secs = 0;
                continue;
            }
            elapsed_secs += 60;
            if elapsed_secs >= hrs * 3600 {
                elapsed_secs = 0;
                let dir = st_bak.active_dir().await;
                match files::create_backup(&dir, "auto") {
                    Ok(name) => st_bak.push_log(format!("[AutoBackup] Saved {name}")).await,
                    Err(e) => st_bak.push_log(format!("[AutoBackup] Skipped: {e}")).await,
                }
            }
        }
    });

    // 2. 2-Way Discord Bot Poller (!cmd + in-game chat relay)
    let st_dsc = st;
    tokio::spawn(async move {
        let client = reqwest::Client::builder()
            .user_agent("VoxelPanel/41.0")
            .build()
            .unwrap_or_default();
        let mut last_id = String::new();
        loop {
            sleep(Duration::from_secs(4)).await;
            let cfg = st_dsc.cfg.read().await.clone();
            if !cfg.discord_enabled || cfg.discord_token.trim().is_empty() || cfg.discord_channel.trim().is_empty() {
                last_id.clear();
                continue;
            }
            let url = format!(
                "https://discord.com/api/v10/channels/{}/messages?limit=5",
                cfg.discord_channel.trim()
            );
            let Ok(resp) = client
                .get(&url)
                .header("Authorization", format!("Bot {}", cfg.discord_token.trim()))
                .send()
                .await
            else {
                continue;
            };
            let Ok(msgs) = resp.json::<Vec<Value>>().await else {
                continue;
            };
            if msgs.is_empty() {
                continue;
            }
            let newest = msgs[0]["id"].as_str().unwrap_or("").to_string();
            if last_id.is_empty() {
                last_id = newest;
                continue;
            }
            let admins: Vec<String> = cfg
                .discord_admins
                .split(',')
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
                .collect();

            for m in msgs.iter().rev() {
                let mid = m["id"].as_str().unwrap_or("");
                if mid <= last_id.as_str() {
                    continue;
                }
                if m["author"]["bot"].as_bool().unwrap_or(false) {
                    continue;
                }
                let uid = m["author"]["id"].as_str().unwrap_or("");
                let uname = m["author"]["username"].as_str().unwrap_or("Discord");
                let content = m["content"].as_str().unwrap_or("").trim();
                if content.is_empty() {
                    continue;
                }
                if let Some(raw_cmd) = content.strip_prefix("!cmd ") {
                    if admins.iter().any(|a| a == uid) {
                        st_dsc.push_log(format!("[Discord !cmd] {uname}: {raw_cmd}")).await;
                        let _ = st_dsc.send_cmd(raw_cmd).await;
                    } else {
                        st_dsc.push_log(format!("[Discord] Denied !cmd from non-admin {uname} ({uid})")).await;
                    }
                } else if st_dsc.is_active_running().await {
                    let safe = content.replace('"', "'").replace('\\', "");
                    let tell = format!(
                        "tellraw @a {{\"rawtext\":[{{\"text\":\"§b[Discord] {uname}: {safe}\"}}]}}"
                    );
                    let _ = st_dsc.send_cmd(&tell).await;
                }
            }
            if !newest.is_empty() {
                last_id = newest;
            }
        }
    });
}
