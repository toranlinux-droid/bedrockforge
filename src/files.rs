use serde::Serialize;
use std::{
    fs,
    io::{Read, Write},
    path::{Component, Path, PathBuf},
};
use walkdir::WalkDir;
use zip::{write::SimpleFileOptions, ZipArchive, ZipWriter};

#[derive(Debug, Clone, Serialize)]
pub struct FileEntry {
    pub name: String,
    pub rel: String,
    pub is_dir: bool,
    pub size: u64,
}

#[derive(Debug, Clone, Serialize)]
pub struct DirListing {
    pub cwd: String,
    pub entries: Vec<FileEntry>,
}

pub fn safe_path(root: &Path, rel: &str) -> Result<PathBuf, String> {
    let base = fs::canonicalize(root).unwrap_or_else(|_| root.to_path_buf());
    let mut cur = base.clone();
    for comp in Path::new(rel.trim_start_matches('/')).components() {
        match comp {
            Component::Normal(p) => cur.push(p),
            Component::CurDir => {}
            _ => return Err("Invalid path component".into()),
        }
    }
    if !cur.starts_with(&base) {
        return Err("Path escapes server directory".into());
    }
    Ok(cur)
}

pub fn list_files(root: &Path, rel: &str) -> Result<DirListing, String> {
    let target = safe_path(root, rel)?;
    if !target.is_dir() {
        return Err("Directory not found".into());
    }
    let base = fs::canonicalize(root).unwrap_or_else(|_| root.to_path_buf());
    let mut entries = Vec::new();
    let rd = fs::read_dir(&target).map_err(|e| e.to_string())?;
    for entry in rd.flatten() {
        let p = entry.path();
        if p.is_symlink() { continue; }
        let name = entry.file_name().to_string_lossy().to_string();
        if name == "__pycache__" || name == "gui.py" || name == "bedrockforge" { continue; }
        let meta = entry.metadata().ok();
        let is_dir = meta.as_ref().map(|m| m.is_dir()).unwrap_or(false);
        let size = if is_dir { 0 } else { meta.map(|m| m.len()).unwrap_or(0) };
        let rel_p = p.strip_prefix(&base).unwrap_or(&p).to_string_lossy().replace('\\', "/");
        entries.push(FileEntry { name, rel: rel_p, is_dir, size });
    }
    entries.sort_by(|a, b| b.is_dir.cmp(&a.is_dir).then_with(|| a.name.to_lowercase().cmp(&b.name.to_lowercase())));
    let cwd = target.strip_prefix(&base).unwrap_or(Path::new("")).to_string_lossy().replace('\\', "/");
    Ok(DirListing { cwd, entries })
}

pub fn read_text_file(root: &Path, rel: &str) -> Result<String, String> {
    let fp = safe_path(root, rel)?;
    let meta = fs::metadata(&fp).map_err(|e| e.to_string())?;
    if !meta.is_file() || meta.len() > 512 * 1024 {
        return Err("File too large or not a regular file".into());
    }
    fs::read_to_string(&fp).map_err(|e| e.to_string())
}

pub fn write_text_file(root: &Path, rel: &str, content: &str) -> Result<(), String> {
    let fp = safe_path(root, rel)?;
    if let Some(parent) = fp.parent() {
        fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    fs::write(&fp, content).map_err(|e| e.to_string())
}

pub fn make_dir(root: &Path, rel: &str) -> Result<(), String> {
    let fp = safe_path(root, rel)?;
    fs::create_dir_all(&fp).map_err(|e| e.to_string())
}

pub fn rename_entry(root: &Path, old_rel: &str, new_rel: &str) -> Result<(), String> {
    let src = safe_path(root, old_rel)?;
    let dst = safe_path(root, new_rel)?;
    fs::rename(&src, &dst).map_err(|e| e.to_string())
}

pub fn delete_entry(root: &Path, rel: &str) -> Result<(), String> {
    let fp = safe_path(root, rel)?;
    let base = fs::canonicalize(root).unwrap_or_else(|_| root.to_path_buf());
    if fp == base {
        return Err("Cannot delete server root".into());
    }
    if fp.is_dir() {
        fs::remove_dir_all(&fp).map_err(|e| e.to_string())
    } else if fp.is_file() {
        fs::remove_file(&fp).map_err(|e| e.to_string())
    } else {
        Err("Path not found".into())
    }
}

#[derive(Debug, Clone, Serialize)]
pub struct BackupInfo {
    pub name: String,
    pub size: u64,
}

pub fn create_backup(root: &Path, prefix: &str) -> Result<String, String> {
    let mut targets = Vec::new();
    for d in ["worlds", "world", "world_nether", "world_the_end"] {
        let p = root.join(d);
        if p.is_dir() { targets.push(p); }
    }
    if targets.is_empty() {
        return Err("No worlds/ or world/ directory found to back up".into());
    }
    let bak_dir = root.join("backups");
    fs::create_dir_all(&bak_dir).map_err(|e| e.to_string())?;
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let fname = format!("{prefix}_{ts}.zip");
    let out_path = bak_dir.join(&fname);
    let file = fs::File::create(&out_path).map_err(|e| e.to_string())?;
    let mut zip = ZipWriter::new(file);
    let opts = SimpleFileOptions::default().compression_method(zip::CompressionMethod::Deflated);

    for t in &targets {
    for entry in WalkDir::new(t).into_iter().flatten() {
        let p = entry.path();
        let rel = p.strip_prefix(root).unwrap_or(p).to_string_lossy().replace('\\', "/");
        if p.is_dir() {
            let _ = zip.add_directory(&rel, opts);
        } else if p.is_file() {
            zip.start_file(&rel, opts).map_err(|e| e.to_string())?;
            let mut f = fs::File::open(p).map_err(|e| e.to_string())?;
            let mut buf = Vec::new();
            f.read_to_end(&mut buf).map_err(|e| e.to_string())?;
            zip.write_all(&buf).map_err(|e| e.to_string())?;
        }
    }
    }
    zip.finish().map_err(|e| e.to_string())?;
    Ok(fname)
}

pub fn list_backups(root: &Path) -> Vec<BackupInfo> {
    let bak_dir = root.join("backups");
    let mut list = Vec::new();
    if let Ok(rd) = fs::read_dir(&bak_dir) {
        for e in rd.flatten() {
            let p = e.path();
            if p.extension().and_then(|s| s.to_str()) == Some("zip") {
                let name = e.file_name().to_string_lossy().to_string();
                let size = e.metadata().map(|m| m.len()).unwrap_or(0);
                list.push(BackupInfo { name, size });
            }
        }
    }
    list.sort_by(|a, b| b.name.cmp(&a.name));
    list
}

pub async fn update_bedrock_engine(root: &Path) -> Result<String, String> {
    if root.join("worlds").is_dir() {
        let _ = create_backup(root, "pre_update");
    }
    let plat = if cfg!(windows) { "serverBedrockWindows" } else { "serverBedrockLinux" };
    let client = reqwest::Client::builder()
        .user_agent("VoxelPanel/41.0")
        .build()
        .map_err(|e| e.to_string())?;
    let resp: serde_json::Value = client
        .get("https://net-secondary.web.minecraft-services.net/api/v1.0/download/links")
        .send()
        .await
        .map_err(|e| e.to_string())?
        .json()
        .await
        .map_err(|e| e.to_string())?;

    let links = resp["result"]["links"].as_array().ok_or("Missing download links")?;
    let dl_url = links
        .iter()
        .find(|x| x["downloadType"].as_str() == Some(plat))
        .and_then(|x| x["downloadUrl"].as_str())
        .ok_or("Platform download URL not found")?;

    let bytes = client.get(dl_url).send().await.map_err(|e| e.to_string())?.bytes().await.map_err(|e| e.to_string())?;
    let cursor = std::io::Cursor::new(bytes);
    let mut archive = ZipArchive::new(cursor).map_err(|e| e.to_string())?;
    let keep = ["server.properties", "allowlist.json", "permissions.json", "panel_config.json", "gui.py", "bedrockforge"];

    for i in 0..archive.len() {
        let mut file = archive.by_index(i).map_err(|e| e.to_string())?;
        let out_rel = match file.enclosed_name() {
            Some(p) => p.to_path_buf(),
            None => continue,
        };
        let top = out_rel.components().next().and_then(|c| c.as_os_str().to_str()).unwrap_or("");
        if keep.contains(&top) || top.starts_with("worlds") || top == "backups" {
            continue;
        }
        let dst = root.join(&out_rel);
        if file.is_dir() {
            let _ = fs::create_dir_all(&dst);
        } else {
            if let Some(p) = dst.parent() { let _ = fs::create_dir_all(p); }
            let mut out_f = fs::File::create(&dst).map_err(|e| e.to_string())?;
            std::io::copy(&mut file, &mut out_f).map_err(|e| e.to_string())?;
        }
    }

    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let bin = root.join("bedrock_server");
        if bin.is_file() {
            let _ = fs::set_permissions(&bin, fs::Permissions::from_mode(0o755));
        }
    }

    Ok(format!("Updated Bedrock engine from {}", dl_url.rsplit('/').next().unwrap_or("archive")))
}

pub fn restore_backup(root: &Path, filename: &str) -> Result<String, String> {
    let bak_path = safe_path(&root.join("backups"), filename)?;
    if !bak_path.is_file() {
        return Err("Backup file not found".into());
    }
    let worlds = root.join("worlds");
    if worlds.is_dir() {
        let ts = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_secs())
            .unwrap_or(0);
        let stash = root.join(format!("worlds_pre_restore_{ts}"));
        fs::rename(&worlds, &stash).map_err(|e| e.to_string())?;
    }
    let file = fs::File::open(&bak_path).map_err(|e| e.to_string())?;
    let mut archive = ZipArchive::new(file).map_err(|e| e.to_string())?;
    for i in 0..archive.len() {
        let mut entry = archive.by_index(i).map_err(|e| e.to_string())?;
        let rel = match entry.enclosed_name() {
            Some(p) => p.to_path_buf(),
            None => continue,
        };
        let dst = root.join(&rel);
        if entry.is_dir() {
            let _ = fs::create_dir_all(&dst);
        } else {
            if let Some(p) = dst.parent() { let _ = fs::create_dir_all(p); }
            let mut out_f = fs::File::create(&dst).map_err(|e| e.to_string())?;
            std::io::copy(&mut entry, &mut out_f).map_err(|e| e.to_string())?;
        }
    }
    Ok(format!("Restored backup {filename}"))
}

pub async fn download_paper_jar(root: &Path) -> Result<String, String> {
    let client = reqwest::Client::builder()
        .user_agent("VoxelPanel/41.0")
        .build()
        .map_err(|e| e.to_string())?;
    let proj: serde_json::Value = client
        .get("https://api.papermc.io/v2/projects/paper")
        .send().await.map_err(|e| e.to_string())?
        .json().await.map_err(|e| e.to_string())?;
    let ver = proj["versions"].as_array().and_then(|a| a.last()).and_then(|v| v.as_str()).ok_or("No PaperMC versions found")?;
    let builds: serde_json::Value = client
        .get(format!("https://api.papermc.io/v2/projects/paper/versions/{ver}"))
        .send().await.map_err(|e| e.to_string())?
        .json().await.map_err(|e| e.to_string())?;
    let build = builds["builds"].as_array().and_then(|a| a.last()).and_then(|b| b.as_u64()).ok_or("No PaperMC builds found")?;
    let jar_name = format!("paper-{ver}-{build}.jar");
    let dl_url = format!("https://api.papermc.io/v2/projects/paper/versions/{ver}/builds/{build}/downloads/{jar_name}");
    let bytes = client.get(&dl_url).send().await.map_err(|e| e.to_string())?.bytes().await.map_err(|e| e.to_string())?;
    fs::write(root.join("server.jar"), &bytes).map_err(|e| e.to_string())?;
    let _ = fs::write(root.join("eula.txt"), "eula=true\n");
    Ok(format!("Downloaded PaperMC {ver} (build #{build}) as server.jar"))
}
