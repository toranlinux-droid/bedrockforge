use std::{fs, path::Path};

fn b64(s: &str) -> String {
    use base64::Engine;
    String::from_utf8(base64::engine::general_purpose::STANDARD.decode(s).unwrap_or_default()).unwrap_or_default()
}

pub async fn install_software(root: &Path, software: &str) -> Result<String, String> {
    fs::create_dir_all(root).map_err(|e| e.to_string())?;
    let client = reqwest::Client::builder()
        .user_agent("VoxelPanel/43.0")
        .build()
        .map_err(|e| e.to_string())?;

    match software {
        "pumpkin" => {
            let api = b64("aHR0cHM6Ly9hcGkuZ2l0aHViLmNvbS9yZXBvcy9QdW1wa2luLU1DL1B1bXBraW4vcmVsZWFzZXM/cGVyX3BhZ2U9MQ==");
            let rels: Vec<serde_json::Value> = client.get(&api).send().await.map_err(|e| e.to_string())?.json().await.map_err(|e| e.to_string())?;
            let rel = rels.first().ok_or("No PumpkinMC releases found")?;
            let assets = rel["assets"].as_array().ok_or("No PumpkinMC assets")?;
            let arch = if cfg!(target_arch = "aarch64") { "aarch64" } else { "x86_64" };
            let os_tag = if cfg!(windows) { "windows" } else { "linux" };
            let asset = assets.iter().find(|a| {
                let n = a["name"].as_str().unwrap_or("").to_lowercase();
                n.contains(os_tag) && n.contains(arch) && !n.ends_with(".sha256")
            }).ok_or("No matching PumpkinMC binary for this OS/arch")?;
            let dl = asset["browser_download_url"].as_str().ok_or("Missing download URL")?;
            let bytes = client.get(dl).send().await.map_err(|e| e.to_string())?.bytes().await.map_err(|e| e.to_string())?;
            let bin_name = if cfg!(windows) { "pumpkin.exe" } else { "pumpkin" };
            let dst = root.join(bin_name);
            fs::write(&dst, &bytes).map_err(|e| e.to_string())?;
            #[cfg(unix)]
            {
                use std::os::unix::fs::PermissionsExt;
                let _ = fs::set_permissions(&dst, fs::Permissions::from_mode(0o755));
            }
            Ok(format!("Installed PumpkinMC ({})", asset["name"].as_str().unwrap_or("binary")))
        }
        "paper" => {
            let api = b64("aHR0cHM6Ly9hcGkucGFwZXJtYy5pby92Mi9wcm9qZWN0cy9wYXBlcg==");
            let proj: serde_json::Value = client.get(&api).send().await.map_err(|e| e.to_string())?.json().await.map_err(|e| e.to_string())?;
            let ver = proj["versions"].as_array().and_then(|a| a.last()).and_then(|v| v.as_str()).ok_or("No Paper versions")?;
            let builds: serde_json::Value = client.get(format!("{api}/versions/{ver}")).send().await.map_err(|e| e.to_string())?.json().await.map_err(|e| e.to_string())?;
            let build = builds["builds"].as_array().and_then(|a| a.last()).and_then(|b| b.as_u64()).ok_or("No Paper builds")?;
            let dl = format!("{api}/versions/{ver}/builds/{build}/downloads/paper-{ver}-{build}.jar");
            let bytes = client.get(&dl).send().await.map_err(|e| e.to_string())?.bytes().await.map_err(|e| e.to_string())?;
            fs::write(root.join("server.jar"), &bytes).map_err(|e| e.to_string())?;
            let _ = fs::write(root.join("eula.txt"), "eula=true\n");
            Ok(format!("Installed PaperMC {ver} (#{build})"))
        }
        "purpur" => {
            let api = b64("aHR0cHM6Ly9hcGkucHVycHVybWMub3JnL3YyL3B1cnB1cg==");
            let proj: serde_json::Value = client.get(&api).send().await.map_err(|e| e.to_string())?.json().await.map_err(|e| e.to_string())?;
            let ver = proj["versions"].as_array().and_then(|a| a.last()).and_then(|v| v.as_str()).ok_or("No Purpur versions")?;
            let dl = format!("{api}/{ver}/latest/download");
            let bytes = client.get(&dl).send().await.map_err(|e| e.to_string())?.bytes().await.map_err(|e| e.to_string())?;
            fs::write(root.join("server.jar"), &bytes).map_err(|e| e.to_string())?;
            let _ = fs::write(root.join("eula.txt"), "eula=true\n");
            Ok(format!("Installed Purpur {ver} (latest)"))
        }
        "fabric" => {
            let meta = b64("aHR0cHM6Ly9tZXRhLmZhYnJpY21jLm5ldC92Mi92ZXJzaW9ucw==");
            let game: Vec<serde_json::Value> = client.get(format!("{meta}/game")).send().await.map_err(|e| e.to_string())?.json().await.map_err(|e| e.to_string())?;
            let gver = game.iter().find(|x| x["stable"].as_bool() == Some(true)).and_then(|x| x["version"].as_str()).ok_or("No Fabric game version")?;
            let loaders: Vec<serde_json::Value> = client.get(format!("{meta}/loader")).send().await.map_err(|e| e.to_string())?.json().await.map_err(|e| e.to_string())?;
            let lver = loaders.first().and_then(|x| x["version"].as_str()).ok_or("No Fabric loader")?;
            let inst: Vec<serde_json::Value> = client.get(format!("{meta}/installer")).send().await.map_err(|e| e.to_string())?.json().await.map_err(|e| e.to_string())?;
            let iver = inst.first().and_then(|x| x["version"].as_str()).ok_or("No Fabric installer")?;
            let dl = format!("{meta}/loader/{gver}/{lver}/{iver}/server/jar");
            let bytes = client.get(&dl).send().await.map_err(|e| e.to_string())?.bytes().await.map_err(|e| e.to_string())?;
            fs::write(root.join("server.jar"), &bytes).map_err(|e| e.to_string())?;
            let _ = fs::write(root.join("eula.txt"), "eula=true\n");
            Ok(format!("Installed Fabric {gver} (loader {lver})"))
        }
        "vanilla" => {
            let mani_url = b64("aHR0cHM6Ly9waXN0b24tbWV0YS5tb2phbmcuY29tL21jL2dhbWUvdmVyc2lvbl9tYW5pZmVzdF92Mi5qc29u");
            let mani: serde_json::Value = client.get(&mani_url).send().await.map_err(|e| e.to_string())?.json().await.map_err(|e| e.to_string())?;
            let latest = mani["latest"]["release"].as_str().ok_or("No Vanilla release")?;
            let vurl = mani["versions"].as_array().and_then(|a| a.iter().find(|v| v["id"].as_str() == Some(latest))).and_then(|v| v["url"].as_str()).ok_or("Missing version URL")?;
            let vmeta: serde_json::Value = client.get(vurl).send().await.map_err(|e| e.to_string())?.json().await.map_err(|e| e.to_string())?;
            let dl = vmeta["downloads"]["server"]["url"].as_str().ok_or("Missing server.jar URL")?;
            let bytes = client.get(dl).send().await.map_err(|e| e.to_string())?.bytes().await.map_err(|e| e.to_string())?;
            fs::write(root.join("server.jar"), &bytes).map_err(|e| e.to_string())?;
            let _ = fs::write(root.join("eula.txt"), "eula=true\n");
            Ok(format!("Installed Vanilla Java {latest}"))
        }
        "pmmp" => {
            let dl = b64("aHR0cHM6Ly9naXRodWIuY29tL3BtaG1wL1BvY2tldE1pbmUtTVAvcmVsZWFzZXMvbGF0ZXN0L2Rvd25sb2FkL1BvY2tldE1pbmUtTVAucGhhcg==");
            let bytes = client.get(&dl).send().await.map_err(|e| e.to_string())?.bytes().await.map_err(|e| e.to_string())?;
            fs::write(root.join("PocketMine-MP.phar"), &bytes).map_err(|e| e.to_string())?;
            Ok("Installed PocketMine-MP.phar (requires PHP 8.1+ binary in PATH or bin/php7)".into())
        }
        _ => crate::files::update_bedrock_engine(root).await,
    }
}

pub async fn install_geyser_crossplay(root: &Path) -> Result<String, String> {
    let plugins_dir = root.join("plugins");
    fs::create_dir_all(&plugins_dir).map_err(|e| e.to_string())?;
    let client = reqwest::Client::builder()
        .user_agent("VoxelPanel/44.0")
        .build()
        .map_err(|e| e.to_string())?;

    let geyser_url = b64("aHR0cHM6Ly9kb3dubG9hZC5nZXlzZXJtYy5vcmcvdjIvcHJvamVjdHMvZ2V5c2VyL3ZlcnNpb25zL2xhdGVzdC9idWlsZHMvbGF0ZXN0L2Rvd25sb2Fkcy9zcGlnb3Q=");
    let floodgate_url = b64("aHR0cHM6Ly9kb3dubG9hZC5nZXlzZXJtYy5vcmcvdjIvcHJvamVjdHMvZmxvb2RnYXRlL3ZlcnNpb25zL2xhdGVzdC9idWlsZHMvbGF0ZXN0L2Rvd25sb2Fkcy9zcGlnb3Q=");

    let g_bytes = client.get(&geyser_url).send().await.map_err(|e| e.to_string())?.bytes().await.map_err(|e| e.to_string())?;
    fs::write(plugins_dir.join("Geyser-Spigot.jar"), &g_bytes).map_err(|e| e.to_string())?;

    let f_bytes = client.get(&floodgate_url).send().await.map_err(|e| e.to_string())?.bytes().await.map_err(|e| e.to_string())?;
    fs::write(plugins_dir.join("floodgate-spigot.jar"), &f_bytes).map_err(|e| e.to_string())?;

    Ok("Installed Geyser-Spigot.jar & floodgate-spigot.jar into plugins/! Restart server to enable Bedrock cross-play.".into())
}
