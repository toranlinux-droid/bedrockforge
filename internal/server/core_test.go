package server

import (
	"archive/zip"
	"bytes"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

func TestSanitizeCommand(t *testing.T) {
	if got := SanitizeCommand("  say hello\nstop  "); got != "say hello" {
		t.Fatalf("SanitizeCommand() = %q", got)
	}
	if got := SanitizeCommand("say\x00 hello"); got != "say hello" {
		t.Fatalf("control characters were not removed: %q", got)
	}
	if got := SanitizeCommand(string(make([]byte, 600))); len(got) > 512 {
		t.Fatalf("command length = %d, want <= 512", len(got))
	}
}

func TestResolveDirectory(t *testing.T) {
	root := t.TempDir()
	home := filepath.Join(root, "home")
	servers := filepath.Join(root, "servers")
	got, err := ResolveDirectory(home, servers, "default")
	if err != nil || got != home {
		t.Fatalf("default instance = %q, %v; want %q", got, err, home)
	}
	if _, err := ResolveDirectory(home, servers, "../escape"); err == nil {
		t.Fatal("expected unsafe instance name to be rejected")
	}
}

func TestResolveDirectoryRejectsSymlink(t *testing.T) {
	root := t.TempDir()
	home, servers, outside := filepath.Join(root, "home"), filepath.Join(root, "servers"), filepath.Join(root, "outside")
	if err := os.MkdirAll(servers, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(outside, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(outside, filepath.Join(servers, "linked")); err != nil {
		t.Skipf("symlinks are unavailable: %v", err)
	}
	if _, err := ResolveDirectory(home, servers, "linked"); err == nil {
		t.Fatal("expected symlink instance to be rejected")
	}
}

func TestGetProperty(t *testing.T) {
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, "server.properties"), []byte("level-name= Test World \n"), 0o600); err != nil {
		t.Fatal(err)
	}
	if got := GetProperty(dir, "level-name", ""); got != "Test World" {
		t.Fatalf("GetProperty() = %q", got)
	}
	if got := GetProperty(dir, "missing", "fallback"); got != "fallback" {
		t.Fatalf("missing property = %q", got)
	}
}

func TestSetPropertiesValidatesAndPreservesComments(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "server.properties")
	if err := os.WriteFile(path, []byte("# server setup\nserver-name=Old\nmax-players=10\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	core := New(dir, false)
	if err := core.SetProperties(map[string]string{
		"server-name":   "New World",
		"view-distance": "20",
		"allow-list":    "true",
	}); err != nil {
		t.Fatal(err)
	}
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(data), "# server setup\n") ||
		!strings.Contains(string(data), "server-name=New World\n") ||
		!strings.Contains(string(data), "view-distance=20\n") || !strings.Contains(string(data), "allow-list=true\n") {
		t.Fatalf("properties were not preserved and updated correctly:\n%s", data)
	}
	before := string(data)
	if err := core.SetProperties(map[string]string{"online-mode": "enabled"}); err == nil {
		t.Fatal("expected invalid boolean property to be rejected")
	}
	after, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if string(after) != before {
		t.Fatal("invalid update changed server.properties")
	}
}

func TestOfflineAllowlistAddRemoveAndValidation(t *testing.T) {
	dir := t.TempDir()
	core := New(dir, false)
	if err := core.ChangeAllowlist("Player One", "add"); err != nil {
		t.Fatal(err)
	}
	entries, err := core.ListAllowlist()
	if err != nil {
		t.Fatal(err)
	}
	if len(entries) != 1 || entries[0].Name != "Player One" {
		t.Fatalf("unexpected allowlist entries: %#v", entries)
	}
	if err := core.ChangeAllowlist("Player One", "remove"); err != nil {
		t.Fatal(err)
	}
	entries, err = core.ListAllowlist()
	if err != nil {
		t.Fatal(err)
	}
	if len(entries) != 0 {
		t.Fatalf("allowlist not cleared: %#v", entries)
	}
	if err := core.ChangeAllowlist(`Player";stop`, "add"); err == nil {
		t.Fatal("expected invalid player name to be rejected")
	}
}

func TestServerLifecycleAndOutputParsing(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("uses a POSIX shell fixture")
	}
	dir := t.TempDir()
	exe := filepath.Join(dir, "bedrock_server")
	script := "#!/bin/sh\n" +
		"echo 'Version: 1.26.70'\n" +
		"echo 'Server started.'\n" +
		"while IFS= read -r line; do [ \"$line\" = stop ] && exit 0; done\n"
	if err := os.WriteFile(exe, []byte(script), 0o755); err != nil {
		t.Fatal(err)
	}
	core := New(dir, false)
	if err := core.Start(); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { core.Shutdown(time.Second) })

	deadline := time.Now().Add(2 * time.Second)
	for time.Now().Before(deadline) {
		status := core.Snapshot()
		if status.Ready && status.Version == "1.26.70" {
			break
		}
		time.Sleep(10 * time.Millisecond)
	}
	status := core.Snapshot()
	if !status.Running || !status.Ready || status.Version != "1.26.70" {
		t.Fatalf("unexpected server status: %#v; logs: %s", status, strings.Join(core.LogLines(), "\n"))
	}
	if err := core.Stop(); err != nil {
		t.Fatal(err)
	}
	deadline = time.Now().Add(2 * time.Second)
	for time.Now().Before(deadline) && core.Snapshot().Running {
		time.Sleep(10 * time.Millisecond)
	}
	if core.Snapshot().Running {
		t.Fatal("server remains running after stop")
	}
}

func TestBackupAndRestoreRoundTrip(t *testing.T) {
	dir := t.TempDir()
	worldFile := filepath.Join(dir, "worlds", "level", "level.dat")
	if err := os.MkdirAll(filepath.Dir(worldFile), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(worldFile, []byte("original world"), 0o600); err != nil {
		t.Fatal(err)
	}
	core := New(dir, false)
	backup, err := core.CreateBackup()
	if err != nil {
		t.Fatal(err)
	}
	if !strings.HasSuffix(backup.Name, ".zip") || backup.Size == 0 {
		t.Fatalf("unexpected backup metadata: %#v", backup)
	}
	if err := os.WriteFile(worldFile, []byte("modified world"), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := core.RestoreBackup(backup.Name); err != nil {
		t.Fatal(err)
	}
	data, err := os.ReadFile(worldFile)
	if err != nil {
		t.Fatal(err)
	}
	if string(data) != "original world" {
		t.Fatalf("restored world contents = %q", data)
	}
}

func TestInstallEnginePreservesExistingSettings(t *testing.T) {
	dir := t.TempDir()
	settings := filepath.Join(dir, "server.properties")
	if err := os.WriteFile(settings, []byte("server-name=My World\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	archive := engineArchive(t, map[string]string{
		engineExecutableName(): "new-engine",
		"server.properties":    "server-name=Default\n",
		"allowlist.json":       "[]",
	})
	server := engineDownloadServer(t, archive)
	defer server.Close()

	core := New(dir, false)
	if err := core.installEngine(context.Background(), server.URL+"/links", server.Client(), false); err != nil {
		t.Fatal(err)
	}
	if !core.EngineInstalled() {
		t.Fatal("engine was not installed")
	}
	engine, err := os.ReadFile(filepath.Join(dir, engineExecutableName()))
	if err != nil {
		t.Fatal(err)
	}
	if string(engine) != "new-engine" {
		t.Fatalf("installed engine contents = %q", engine)
	}
	if runtime.GOOS != "windows" {
		info, err := os.Stat(filepath.Join(dir, engineExecutableName()))
		if err != nil {
			t.Fatal(err)
		}
		if info.Mode().Perm()&0o111 == 0 {
			t.Fatal("installed engine is not executable")
		}
	}
	config, err := os.ReadFile(settings)
	if err != nil {
		t.Fatal(err)
	}
	if string(config) != "server-name=My World\n" {
		t.Fatalf("existing server properties were overwritten: %q", config)
	}
	if _, err := os.Stat(filepath.Join(dir, "allowlist.json")); err != nil {
		t.Fatalf("allowlist was not installed: %v", err)
	}
}

func TestUpdateEngineBacksUpAndPreservesWorld(t *testing.T) {
	dir := t.TempDir()
	enginePath := filepath.Join(dir, engineExecutableName())
	if err := os.WriteFile(enginePath, []byte("old-engine"), 0o755); err != nil {
		t.Fatal(err)
	}
	worldFile := filepath.Join(dir, "worlds", "level", "level.dat")
	if err := os.MkdirAll(filepath.Dir(worldFile), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(worldFile, []byte("my-world"), 0o600); err != nil {
		t.Fatal(err)
	}
	archive := engineArchive(t, map[string]string{
		engineExecutableName():                 "updated-engine",
		"server.properties":                    "server-name=Default\n",
		"worlds/level/level.dat":               "package-world",
		"worlds/level/db/000001.ldb":           "package-data",
		"allowlist.json":                       "[]",
		"behavior_packs/vanilla/manifest.json": "{}",
	})
	server := engineDownloadServer(t, archive)
	defer server.Close()

	core := New(dir, false)
	if err := core.installEngine(context.Background(), server.URL+"/links", server.Client(), true); err != nil {
		t.Fatal(err)
	}
	world, err := os.ReadFile(worldFile)
	if err != nil {
		t.Fatal(err)
	}
	if string(world) != "my-world" {
		t.Fatalf("update replaced the existing world: %q", world)
	}
	backups, err := core.ListBackups()
	if err != nil {
		t.Fatal(err)
	}
	if len(backups) != 1 {
		t.Fatalf("backup count = %d, want 1", len(backups))
	}
	engine, err := os.ReadFile(enginePath)
	if err != nil {
		t.Fatal(err)
	}
	if string(engine) != "updated-engine" {
		t.Fatalf("updated engine contents = %q", engine)
	}
}

func TestInstallEngineRejectsUnsafeArchive(t *testing.T) {
	dir := t.TempDir()
	archive := engineArchive(t, map[string]string{
		engineExecutableName(): "engine",
		"../escape.txt":        "unsafe",
	})
	server := engineDownloadServer(t, archive)
	defer server.Close()
	core := New(dir, false)
	if err := core.installEngine(context.Background(), server.URL+"/links", server.Client(), false); err == nil {
		t.Fatal("expected unsafe archive to be rejected")
	}
	if _, err := os.Stat(filepath.Join(dir, engineExecutableName())); !os.IsNotExist(err) {
		t.Fatalf("unsafe archive installed engine: %v", err)
	}
	if _, err := os.Stat(filepath.Join(filepath.Dir(dir), "escape.txt")); !os.IsNotExist(err) {
		t.Fatalf("unsafe archive escaped staging directory: %v", err)
	}
}

func TestInstallEngineRejectsDestinationSymlink(t *testing.T) {
	dir := t.TempDir()
	outside := filepath.Join(t.TempDir(), "outside")
	if err := os.MkdirAll(outside, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(outside, filepath.Join(dir, "behavior_packs")); err != nil {
		t.Skipf("symlinks are unavailable: %v", err)
	}
	archive := engineArchive(t, map[string]string{
		engineExecutableName():    "engine",
		"behavior_packs/pack.txt": "package",
	})
	server := engineDownloadServer(t, archive)
	defer server.Close()
	core := New(dir, false)
	if err := core.installEngine(context.Background(), server.URL+"/links", server.Client(), false); err == nil {
		t.Fatal("expected destination symlink to be rejected")
	}
	if _, err := os.Stat(filepath.Join(dir, engineExecutableName())); !os.IsNotExist(err) {
		t.Fatalf("engine was installed despite unsafe destination: %v", err)
	}
	if _, err := os.Stat(filepath.Join(outside, "pack.txt")); !os.IsNotExist(err) {
		t.Fatalf("engine install wrote through destination symlink: %v", err)
	}
}

func engineExecutableName() string {
	if runtime.GOOS == "windows" {
		return "bedrock_server.exe"
	}
	return "bedrock_server"
}

func engineArchive(t *testing.T, files map[string]string) []byte {
	t.Helper()
	var data bytes.Buffer
	writer := zip.NewWriter(&data)
	for name, content := range files {
		entry, err := writer.Create(name)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := entry.Write([]byte(content)); err != nil {
			t.Fatal(err)
		}
	}
	if err := writer.Close(); err != nil {
		t.Fatal(err)
	}
	return data.Bytes()
}

func engineDownloadServer(t *testing.T, archive []byte) *httptest.Server {
	t.Helper()
	server := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/links":
			platform, err := engineDownloadType()
			if err != nil {
				t.Error(err)
				http.Error(w, "unsupported platform", http.StatusInternalServerError)
				return
			}
			_ = json.NewEncoder(w).Encode(map[string]any{
				"result": map[string]any{"links": []map[string]string{{
					"downloadType": platform,
					"downloadUrl":  "https://" + r.Host + "/bds.zip",
				}}},
			})
		case "/bds.zip":
			w.Header().Set("Content-Type", "application/zip")
			_, _ = w.Write(archive)
		default:
			http.NotFound(w, r)
		}
	}))
	return server
}

func TestRestoreRejectsUnsafeArchivePath(t *testing.T) {
	dir := t.TempDir()
	core := New(dir, false)
	if err := os.MkdirAll(core.backupDirectory(), 0o700); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(core.backupDirectory(), "unsafe.zip")
	file, err := os.Create(path)
	if err != nil {
		t.Fatal(err)
	}
	writer := zip.NewWriter(file)
	for name, content := range map[string]string{
		"worlds/level/level.dat": "level",
		"../escape.txt":          "unsafe",
	} {
		entry, err := writer.Create(name)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := entry.Write([]byte(content)); err != nil {
			t.Fatal(err)
		}
	}
	if err := writer.Close(); err != nil {
		t.Fatal(err)
	}
	if err := file.Close(); err != nil {
		t.Fatal(err)
	}
	if err := core.RestoreBackup("unsafe.zip"); err == nil {
		t.Fatal("expected unsafe archive path to be rejected")
	}
	if _, err := os.Stat(filepath.Join(dir, "escape.txt")); !os.IsNotExist(err) {
		t.Fatalf("unsafe extraction created a file: %v", err)
	}
}
