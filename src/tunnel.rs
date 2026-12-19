use serde::Serialize;
use std::{process::Stdio, sync::Arc};
use tokio::{
    io::{AsyncBufReadExt, BufReader},
    process::{Child, Command},
    sync::{Mutex, RwLock},
};

#[derive(Debug, Clone, Serialize)]
pub struct TunnelStatus {
    pub installed: bool,
    pub running: bool,
    pub claim_url: String,
    pub public_addr: String,
    pub last_line: String,
}

pub struct TunnelState {
    pub running: RwLock<bool>,
    pub claim_url: RwLock<String>,
    pub public_addr: RwLock<String>,
    pub last_line: RwLock<String>,
    pub child: Mutex<Option<Child>>,
}

impl TunnelState {
    pub fn new() -> Arc<Self> {
        Arc::new(Self {
            running: RwLock::new(false),
            claim_url: RwLock::new(String::new()),
            public_addr: RwLock::new(String::new()),
            last_line: RwLock::new("Tunnel stopped".into()),
            child: Mutex::new(None),
        })
    }

    pub fn is_installed() -> bool {
        std::process::Command::new("which")
            .arg("playit")
            .output()
            .map(|o| o.status.success())
            .unwrap_or(false)
    }

    pub async fn status(&self) -> TunnelStatus {
        TunnelStatus {
            installed: Self::is_installed(),
            running: *self.running.read().await,
            claim_url: self.claim_url.read().await.clone(),
            public_addr: self.public_addr.read().await.clone(),
            last_line: self.last_line.read().await.clone(),
        }
    }

    pub async fn start(self: &Arc<Self>) -> Result<(), String> {
        if *self.running.read().await {
            return Err("Playit tunnel is already running".into());
        }
        if !Self::is_installed() {
            return Err("playit CLI not installed (run: sudo apt install playit)".into());
        }
        let mut child = Command::new("playit")
            .arg("--stdout")
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .map_err(|e| format!("Failed to start playit: {e}"))?;

        *self.running.write().await = true;
        *self.last_line.write().await = "Connecting to Playit.gg...".into();

        let stdout = child.stdout.take();
        let stderr = child.stderr.take();
        *self.child.lock().await = Some(child);

        for stream in [stdout.map(|s| Box::new(BufReader::new(s)) as Box<dyn tokio::io::AsyncBufRead + Unpin + Send>),
                       stderr.map(|s| Box::new(BufReader::new(s)) as Box<dyn tokio::io::AsyncBufRead + Unpin + Send>)] {
            if let Some(reader) = stream {
                let st = self.clone();
                tokio::spawn(async move {
                    let mut lines = reader.lines();
                    while let Ok(Some(line)) = lines.next_line().await {
                        let clean = line.trim().to_string();
                        if !clean.is_empty() {
                            *st.last_line.write().await = clean.clone();
                        }
                        for tok in clean.split_whitespace() {
                            let t = tok.trim_matches(|c: char| c == '"' || c == '\'' || c == ',' || c == '(' || c == ')');
                            if t.starts_with("https://playit.gg") {
                                *st.claim_url.write().await = t.to_string();
                            } else if t.contains(".joinmc.link") || t.contains(".at.playit.gg") {
                                *st.public_addr.write().await = t.to_string();
                            }
                        }
                    }
                });
            }
        }

        let st = self.clone();
        tokio::spawn(async move {
            loop {
                tokio::time::sleep(std::time::Duration::from_millis(600)).await;
                let exited = {
                    let mut cg = st.child.lock().await;
                    if let Some(c) = cg.as_mut() {
                        matches!(c.try_wait(), Ok(Some(_)))
                    } else {
                        true
                    }
                };
                if exited {
                    *st.child.lock().await = None;
                    *st.running.write().await = false;
                    *st.last_line.write().await = "Tunnel stopped".into();
                    break;
                }
            }
        });

        Ok(())
    }

    pub async fn stop(&self) -> Result<(), String> {
        if let Some(mut c) = self.child.lock().await.take() {
            let _ = c.kill().await;
        }
        *self.running.write().await = false;
        *self.last_line.write().await = "Tunnel stopped".into();
        Ok(())
    }
}
