package server

import (
	"archive/zip"
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path"
	"path/filepath"
	"regexp"
	"runtime"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

const maxLogLines = 2000
const maxRestoreBytes = 500 * 1024 * 1024
const maxEngineArchiveBytes = 1024 * 1024 * 1024
const maxEngineExtractBytes = 2 * 1024 * 1024 * 1024

const engineLinksURL = "https://net-secondary.minecraft-services.net/api/v1.0/download/links"

type BackupInfo struct {
	Name    string    `json:"name"`
	Size    int64     `json:"size"`
	Created time.Time `json:"created"`
}

var (
	versionPattern = regexp.MustCompile(`\bVersion: (\d+(?:\.\d+)+)`)
	joinPattern    = regexp.MustCompile(`Player connected: (.+?), xuid:`)
	leavePattern   = regexp.MustCompile(`Player disconnected: (.+?), xuid:`)
	controlChars   = regexp.MustCompile(`[\x00-\x1f\x7f]`)
)

type Snapshot struct {
	Running         bool     `json:"running"`
	Ready           bool     `json:"ready"`
	EngineInstalled bool     `json:"engineInstalled"`
	Version         string   `json:"version"`
	Players         []string `json:"players"`
}

type Core struct {
	dir      string
	watchdog bool

	mu       sync.Mutex
	backupMu sync.Mutex
	proc     *exec.Cmd
	stdin    io.WriteCloser
	done     chan struct{}
	running  bool
	ready    bool
	version  string
	players  map[string]struct{}
	logs     []string
	stopping bool
	crashes  []time.Time
}

func New(dir string, watchdog bool) *Core {
	return &Core{
		dir:      dir,
		watchdog: watchdog,
		players:  make(map[string]struct{}),
	}
}

func (c *Core) Directory() string { return c.dir }

func (c *Core) enginePath() string {
	executable := "bedrock_server"
	if runtime.GOOS == "windows" {
		executable += ".exe"
	}
	return filepath.Join(c.dir, executable)
}

func (c *Core) EngineInstalled() bool {
	info, err := os.Stat(c.enginePath())
	return err == nil && info.Mode().IsRegular()
}

func (c *Core) InstallEngine(ctx context.Context) error {
	client := &http.Client{Timeout: 2 * time.Minute}
	return c.installEngine(ctx, engineLinksURL, client, false)
}

func (c *Core) UpdateEngine(ctx context.Context) error {
	client := &http.Client{Timeout: 2 * time.Minute}
	return c.installEngine(ctx, engineLinksURL, client, true)
}

func (c *Core) installEngine(ctx context.Context, linksURL string, client *http.Client, update bool) error {
	if update {
		worlds := filepath.Join(c.dir, "worlds")
		if info, err := os.Stat(worlds); err == nil && info.IsDir() {
			if _, err := c.CreateBackup(); err != nil {
				return fmt.Errorf("engine update cancelled because the world backup failed: %w", err)
			}
		} else if err != nil && !errors.Is(err, os.ErrNotExist) {
			return fmt.Errorf("inspect worlds before update: %w", err)
		}
	} else if c.EngineInstalled() {
		return errors.New("Bedrock server is already installed; use update instead")
	}

	c.backupMu.Lock()
	defer c.backupMu.Unlock()
	if c.Snapshot().Running {
		return errors.New("stop the server before installing or updating the engine")
	}
	if !update && c.EngineInstalled() {
		return errors.New("Bedrock server is already installed; use update instead")
	}
	if err := os.MkdirAll(c.dir, 0o755); err != nil {
		return fmt.Errorf("create server directory: %w", err)
	}
	stage, err := os.MkdirTemp(c.dir, ".engine-install-")
	if err != nil {
		return fmt.Errorf("create engine staging directory: %w", err)
	}
	defer os.RemoveAll(stage)

	downloadURL, err := latestEngineDownloadURL(ctx, client, linksURL)
	if err != nil {
		return err
	}
	archivePath := filepath.Join(stage, "bedrock-server.zip")
	if err := downloadEngineArchive(ctx, client, downloadURL, archivePath); err != nil {
		return err
	}
	extractDir := filepath.Join(stage, "extract")
	if err := os.Mkdir(extractDir, 0o700); err != nil {
		return fmt.Errorf("create engine extraction directory: %w", err)
	}
	if err := extractEngineArchive(archivePath, extractDir, filepath.Base(c.enginePath())); err != nil {
		return err
	}
	if err := installEngineFiles(extractDir, c.dir, filepath.Base(c.enginePath())); err != nil {
		return fmt.Errorf("install Bedrock server files: %w", err)
	}
	c.log("[Engine] Bedrock server installed or updated successfully")
	return nil
}

func latestEngineDownloadURL(ctx context.Context, client *http.Client, linksURL string) (string, error) {
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, linksURL, nil)
	if err != nil {
		return "", fmt.Errorf("create Bedrock download link request: %w", err)
	}
	request.Header.Set("User-Agent", "BedrockForge")
	response, err := client.Do(request)
	if err != nil {
		return "", fmt.Errorf("fetch Bedrock download links: %w", err)
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK || response.Request.URL.Scheme != "https" {
		return "", fmt.Errorf("fetch Bedrock download links: HTTP %s", response.Status)
	}
	var body struct {
		Result struct {
			Links []struct {
				DownloadType string `json:"downloadType"`
				DownloadURL  string `json:"downloadUrl"`
			} `json:"links"`
		} `json:"result"`
	}
	decoder := json.NewDecoder(io.LimitReader(response.Body, 1024*1024))
	if err := decoder.Decode(&body); err != nil {
		return "", fmt.Errorf("parse Bedrock download links: %w", err)
	}
	platform, err := engineDownloadType()
	if err != nil {
		return "", err
	}
	for _, link := range body.Result.Links {
		if link.DownloadType != platform {
			continue
		}
		parsed, err := url.Parse(link.DownloadURL)
		if err != nil || parsed.Scheme != "https" || parsed.Host == "" || parsed.User != nil {
			return "", errors.New("Bedrock download service returned an invalid HTTPS URL")
		}
		return parsed.String(), nil
	}
	return "", fmt.Errorf("Bedrock download service has no %s package", platform)
}

func engineDownloadType() (string, error) {
	switch runtime.GOOS {
	case "linux":
		return "serverBedrockLinux", nil
	case "windows":
		return "serverBedrockWindows", nil
	default:
		return "", fmt.Errorf("automatic Bedrock server installation is not supported on %s", runtime.GOOS)
	}
}

func downloadEngineArchive(ctx context.Context, client *http.Client, downloadURL, destination string) error {
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, downloadURL, nil)
	if err != nil {
		return fmt.Errorf("create Bedrock archive request: %w", err)
	}
	request.Header.Set("User-Agent", "BedrockForge")
	response, err := client.Do(request)
	if err != nil {
		return fmt.Errorf("download Bedrock server: %w", err)
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK || response.Request.URL.Scheme != "https" {
		return fmt.Errorf("download Bedrock server: unexpected response %s", response.Status)
	}
	if response.ContentLength > maxEngineArchiveBytes {
		return errors.New("Bedrock server archive exceeds the 1 GiB download limit")
	}
	file, err := os.OpenFile(destination, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o600)
	if err != nil {
		return fmt.Errorf("create Bedrock archive file: %w", err)
	}
	written, copyErr := io.Copy(file, io.LimitReader(response.Body, maxEngineArchiveBytes+1))
	syncErr, closeErr := file.Sync(), file.Close()
	if copyErr != nil || syncErr != nil || closeErr != nil {
		_ = os.Remove(destination)
		if copyErr != nil {
			return fmt.Errorf("download Bedrock server: %w", copyErr)
		}
		if syncErr != nil {
			return fmt.Errorf("sync Bedrock archive: %w", syncErr)
		}
		return fmt.Errorf("close Bedrock archive: %w", closeErr)
	}
	if written > maxEngineArchiveBytes {
		_ = os.Remove(destination)
		return errors.New("Bedrock server archive exceeds the 1 GiB download limit")
	}
	return nil
}

func extractEngineArchive(archivePath, destination, executable string) error {
	archive, err := zip.OpenReader(archivePath)
	if err != nil {
		return fmt.Errorf("open Bedrock server archive: %w", err)
	}
	defer archive.Close()
	var total uint64
	foundExecutable := false
	seen := make(map[string]bool, len(archive.File))
	for _, item := range archive.File {
		name := item.Name
		clean := path.Clean(name)
		if name == "" || strings.Contains(name, "\\") || path.IsAbs(name) ||
			clean == "." || clean == ".." || strings.HasPrefix(clean, "../") {
			return errors.New("Bedrock server archive contains an unsafe path")
		}
		if seen[clean] {
			return errors.New("Bedrock server archive contains duplicate paths")
		}
		seen[clean] = true
		if item.Mode()&os.ModeSymlink != 0 || (!item.FileInfo().IsDir() && !item.Mode().IsRegular()) {
			return errors.New("Bedrock server archive contains an unsupported file type")
		}
		if item.UncompressedSize64 > uint64(maxEngineExtractBytes)-total {
			return errors.New("Bedrock server archive exceeds the 2 GiB extraction limit")
		}
		total += item.UncompressedSize64
		if clean == executable && !item.FileInfo().IsDir() {
			foundExecutable = true
		}
	}
	if !foundExecutable {
		return fmt.Errorf("Bedrock server archive does not contain %s", executable)
	}
	for _, item := range archive.File {
		if item.FileInfo().IsDir() {
			continue
		}
		name := filepath.Join(destination, filepath.FromSlash(path.Clean(item.Name)))
		if err := os.MkdirAll(filepath.Dir(name), 0o700); err != nil {
			return fmt.Errorf("create extracted Bedrock directory: %w", err)
		}
		mode := item.Mode().Perm() & 0o755
		if mode == 0 {
			mode = 0o644
		}
		if path.Clean(item.Name) == executable {
			mode = 0o755
		}
		target, err := os.OpenFile(name, os.O_WRONLY|os.O_CREATE|os.O_EXCL, mode)
		if err != nil {
			return fmt.Errorf("create extracted Bedrock file: %w", err)
		}
		source, err := item.Open()
		if err != nil {
			_ = target.Close()
			return fmt.Errorf("read Bedrock archive entry: %w", err)
		}
		written, copyErr := io.Copy(target, io.LimitReader(source, int64(item.UncompressedSize64)+1))
		targetCloseErr, sourceCloseErr := target.Close(), source.Close()
		if copyErr != nil || targetCloseErr != nil || sourceCloseErr != nil || uint64(written) != item.UncompressedSize64 {
			return errors.New("extract Bedrock server archive entry failed")
		}
	}
	return nil
}

func installEngineFiles(source, destination, executable string) error {
	preserved := map[string]bool{
		"allowlist.json": true, "backups": true, "panel_config.json": true,
		"permissions.json": true, "server.properties": true, "worlds": true,
	}
	preserveExisting := make(map[string]bool, len(preserved))
	for name := range preserved {
		if _, err := os.Lstat(filepath.Join(destination, name)); err == nil {
			preserveExisting[name] = true
		} else if !errors.Is(err, os.ErrNotExist) {
			return fmt.Errorf("inspect preserved server data %s: %w", name, err)
		}
	}
	type installFile struct {
		source string
		target string
		rel    string
	}
	var files []installFile
	err := filepath.WalkDir(source, func(sourcePath string, entry os.DirEntry, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		rel, err := filepath.Rel(source, sourcePath)
		if err != nil {
			return err
		}
		relSlash := filepath.ToSlash(rel)
		topLevel := strings.SplitN(relSlash, "/", 2)[0]
		if strings.HasPrefix(topLevel, "worlds_") {
			if entry.IsDir() {
				return filepath.SkipDir
			}
			return nil
		}
		if preserveExisting[topLevel] {
			if entry.IsDir() {
				return filepath.SkipDir
			}
			return nil
		}
		target := filepath.Join(destination, rel)
		if entry.IsDir() {
			return ensureInstallDirectory(destination, target)
		}
		if err := ensureInstallDirectory(destination, filepath.Dir(target)); err != nil {
			return err
		}
		if info, err := os.Lstat(target); err == nil {
			if info.Mode()&os.ModeSymlink != 0 || !info.Mode().IsRegular() {
				return fmt.Errorf("unsafe engine destination file %s", target)
			}
		} else if !errors.Is(err, os.ErrNotExist) {
			return err
		}
		files = append(files, installFile{source: sourcePath, target: target, rel: rel})
		return nil
	})
	if err != nil {
		return err
	}
	rollbackDir, err := os.MkdirTemp(destination, ".engine-rollback-")
	if err != nil {
		return fmt.Errorf("create engine rollback directory: %w", err)
	}
	defer os.RemoveAll(rollbackDir)
	type installedFile struct {
		target    string
		backup    string
		hadBackup bool
	}
	installed := make([]installedFile, 0, len(files))
	rollback := func(cause error) error {
		var rollbackErrs []error
		for i := len(installed) - 1; i >= 0; i-- {
			file := installed[i]
			if err := os.Remove(file.target); err != nil && !errors.Is(err, os.ErrNotExist) {
				rollbackErrs = append(rollbackErrs, fmt.Errorf("remove partially installed file %s: %w", file.target, err))
				continue
			}
			if file.hadBackup {
				if err := os.Rename(file.backup, file.target); err != nil {
					rollbackErrs = append(rollbackErrs, fmt.Errorf("restore previous file %s: %w", file.target, err))
				}
			}
		}
		return errors.Join(append([]error{cause}, rollbackErrs...)...)
	}
	for _, file := range files {
		current := installedFile{target: file.target}
		if _, err := os.Lstat(file.target); err == nil {
			current.backup = filepath.Join(rollbackDir, file.rel)
			if err := os.MkdirAll(filepath.Dir(current.backup), 0o700); err != nil {
				return rollback(fmt.Errorf("prepare engine rollback for %s: %w", file.target, err))
			}
			if err := os.Rename(file.target, current.backup); err != nil {
				return rollback(fmt.Errorf("preserve previous engine file %s: %w", file.target, err))
			}
			current.hadBackup = true
		} else if !errors.Is(err, os.ErrNotExist) {
			return rollback(fmt.Errorf("inspect engine destination %s: %w", file.target, err))
		}
		installed = append(installed, current)
		if err := os.Rename(file.source, file.target); err != nil {
			return rollback(fmt.Errorf("install engine file %s: %w", file.target, err))
		}
		if filepath.Base(file.target) == executable && runtime.GOOS != "windows" {
			if err := os.Chmod(file.target, 0o755); err != nil {
				return rollback(fmt.Errorf("set engine executable permissions: %w", err))
			}
		}
	}
	return nil
}

func (c *Core) backupDirectory() string {
	return filepath.Join(c.dir, "backups")
}

func (c *Core) LogLines() []string {
	c.mu.Lock()
	defer c.mu.Unlock()
	return append([]string(nil), c.logs...)
}

func (c *Core) Snapshot() Snapshot {
	c.mu.Lock()
	defer c.mu.Unlock()
	players := make([]string, 0, len(c.players))
	for name := range c.players {
		players = append(players, name)
	}
	sort.Strings(players)
	return Snapshot{
		Running:         c.running,
		Ready:           c.ready,
		EngineInstalled: c.EngineInstalled(),
		Version:         c.version,
		Players:         players,
	}
}

func (c *Core) Start() error {
	c.backupMu.Lock()
	defer c.backupMu.Unlock()
	c.mu.Lock()
	if c.running {
		c.mu.Unlock()
		return errors.New("server is already running")
	}
	exe := c.enginePath()
	info, err := os.Stat(exe)
	if err != nil || info.IsDir() {
		c.mu.Unlock()
		return fmt.Errorf("bedrock_server not found in %s", c.dir)
	}
	if runtime.GOOS != "windows" && info.Mode().Perm()&0o111 == 0 {
		if err := os.Chmod(exe, info.Mode().Perm()|0o755); err != nil {
			c.mu.Unlock()
			return fmt.Errorf("make bedrock_server executable: %w", err)
		}
	}
	cmd := exec.Command(exe)
	cmd.Dir = c.dir
	if runtime.GOOS != "windows" {
		lib := os.Getenv("LD_LIBRARY_PATH")
		if lib != "" {
			cmd.Env = append(os.Environ(), "LD_LIBRARY_PATH="+c.dir+string(os.PathListSeparator)+lib)
		} else {
			cmd.Env = append(os.Environ(), "LD_LIBRARY_PATH="+c.dir)
		}
	}
	stdin, err := cmd.StdinPipe()
	if err != nil {
		c.mu.Unlock()
		return fmt.Errorf("open server stdin: %w", err)
	}
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		c.mu.Unlock()
		return fmt.Errorf("open server stdout: %w", err)
	}
	cmd.Stderr = cmd.Stdout
	if err := cmd.Start(); err != nil {
		c.mu.Unlock()
		return fmt.Errorf("start bedrock_server: %w", err)
	}
	done := make(chan struct{})
	c.proc, c.stdin, c.done = cmd, stdin, done
	c.running = true
	c.ready, c.stopping = false, false
	clear(c.players)
	c.mu.Unlock()

	go c.readOutput(cmd, stdout, done)
	return nil
}

func (c *Core) readOutput(cmd *exec.Cmd, output io.Reader, done chan struct{}) {
	scanner := bufio.NewScanner(output)
	scanner.Buffer(make([]byte, 4096), 1024*1024)
	for scanner.Scan() {
		c.parseLine(scanner.Text())
	}
	if err := scanner.Err(); err != nil {
		c.log("[Error] reading server output: " + err.Error())
	}
	err := cmd.Wait()
	c.mu.Lock()
	if c.proc != cmd {
		c.mu.Unlock()
		close(done)
		return
	}
	c.running = false
	c.ready = false
	clear(c.players)
	c.stdin = nil
	c.logLocked(fmt.Sprintf("[Server] exited (%s)", exitCode(err)))
	restart := c.watchdog && !c.stopping && err != nil && c.allowRestartLocked()
	c.mu.Unlock()
	close(done)
	if restart {
		c.log("[Watchdog] server crashed; restarting in 5 seconds")
		time.AfterFunc(5*time.Second, func() {
			if err := c.Start(); err != nil {
				c.log("[Watchdog] restart failed: " + err.Error())
			}
		})
	}
}

func exitCode(err error) string {
	if err == nil {
		return "0"
	}
	var exitErr *exec.ExitError
	if errors.As(err, &exitErr) {
		return strconv.Itoa(exitErr.ExitCode())
	}
	return err.Error()
}

func (c *Core) allowRestartLocked() bool {
	now := time.Now()
	recent := c.crashes[:0]
	for _, t := range c.crashes {
		if now.Sub(t) < 10*time.Minute {
			recent = append(recent, t)
		}
	}
	c.crashes = append(recent, now)
	if len(c.crashes) > 3 {
		c.logLocked("[Watchdog] 3 crashes in 10 minutes; giving up")
		return false
	}
	return true
}

func (c *Core) parseLine(line string) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if match := versionPattern.FindStringSubmatch(line); len(match) > 1 && c.version == "" {
		c.version = match[1]
	}
	if strings.Contains(line, "Server started.") {
		c.ready = true
		c.logLocked(line)
		return
	}
	if match := joinPattern.FindStringSubmatch(line); len(match) > 1 {
		c.players[match[1]] = struct{}{}
	}
	if match := leavePattern.FindStringSubmatch(line); len(match) > 1 {
		delete(c.players, match[1])
	}
	c.logLocked(line)
}

func (c *Core) Send(command string) error {
	command = SanitizeCommand(command)
	if command == "" {
		return errors.New("command is empty")
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	if !c.running || c.stdin == nil {
		return errors.New("server is not running")
	}
	if _, err := io.WriteString(c.stdin, command+"\n"); err != nil {
		return fmt.Errorf("send server command: %w", err)
	}
	return nil
}

func SanitizeCommand(command string) string {
	command = strings.TrimSpace(strings.SplitN(command, "\n", 2)[0])
	command = strings.TrimSpace(controlChars.ReplaceAllString(command, ""))
	if len(command) > 512 {
		command = command[:512]
	}
	return command
}

func (c *Core) Stop() error {
	c.mu.Lock()
	c.stopping = true
	running := c.running
	c.mu.Unlock()
	if !running {
		return errors.New("server is not running")
	}
	return c.Send("stop")
}

func (c *Core) Shutdown(timeout time.Duration) {
	c.mu.Lock()
	cmd, done := c.proc, c.done
	running := c.running
	c.stopping = true
	c.mu.Unlock()
	if !running {
		return
	}
	if err := c.Send("stop"); err != nil {
		_ = cmd.Process.Kill()
		select {
		case <-done:
		case <-time.After(5 * time.Second):
		}
		return
	}
	select {
	case <-done:
	case <-time.After(timeout):
		_ = cmd.Process.Kill()
		<-done
	}
}

func (c *Core) CreateBackup() (BackupInfo, error) {
	c.backupMu.Lock()
	defer c.backupMu.Unlock()
	if c.Snapshot().Running {
		return BackupInfo{}, errors.New("stop the server before creating a backup")
	}
	worlds := filepath.Join(c.dir, "worlds")
	if info, err := os.Stat(worlds); err != nil || !info.IsDir() {
		return BackupInfo{}, errors.New("no worlds folder found")
	}
	if err := os.MkdirAll(c.backupDirectory(), 0o700); err != nil {
		return BackupInfo{}, fmt.Errorf("create backup directory: %w", err)
	}
	created := time.Now()
	name := "world_" + created.Format("20060102_150405.000000000") + ".zip"
	path := filepath.Join(c.backupDirectory(), name)
	tmp := path + ".part"
	file, err := os.OpenFile(tmp, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o600)
	if err != nil {
		return BackupInfo{}, fmt.Errorf("create backup: %w", err)
	}
	writer := zip.NewWriter(file)
	walkErr := filepath.WalkDir(worlds, func(path string, entry os.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if entry.Type()&os.ModeSymlink != 0 {
			return fmt.Errorf("world contains a symlink: %s", path)
		}
		if entry.IsDir() {
			return nil
		}
		info, err := entry.Info()
		if err != nil {
			return err
		}
		if !info.Mode().IsRegular() {
			return fmt.Errorf("world contains a non-regular file: %s", path)
		}
		rel, err := filepath.Rel(c.dir, path)
		if err != nil {
			return err
		}
		header, err := zip.FileInfoHeader(info)
		if err != nil {
			return err
		}
		header.Name = filepath.ToSlash(rel)
		header.Method = zip.Deflate
		dst, err := writer.CreateHeader(header)
		if err != nil {
			return err
		}
		src, err := os.Open(path)
		if err != nil {
			return err
		}
		_, copyErr := io.Copy(dst, src)
		closeErr := src.Close()
		if copyErr != nil {
			return copyErr
		}
		return closeErr
	})
	closeZipErr := writer.Close()
	closeFileErr := file.Close()
	if walkErr != nil || closeZipErr != nil || closeFileErr != nil {
		_ = os.Remove(tmp)
		if walkErr != nil {
			return BackupInfo{}, fmt.Errorf("create backup: %w", walkErr)
		}
		if closeZipErr != nil {
			return BackupInfo{}, fmt.Errorf("finish backup: %w", closeZipErr)
		}
		return BackupInfo{}, fmt.Errorf("close backup: %w", closeFileErr)
	}
	if err := os.Rename(tmp, path); err != nil {
		_ = os.Remove(tmp)
		return BackupInfo{}, fmt.Errorf("finalize backup: %w", err)
	}
	info, err := os.Stat(path)
	if err != nil {
		return BackupInfo{}, err
	}
	return BackupInfo{Name: name, Size: info.Size(), Created: created}, nil
}

func (c *Core) ListBackups() ([]BackupInfo, error) {
	entries, err := os.ReadDir(c.backupDirectory())
	if errors.Is(err, os.ErrNotExist) {
		return []BackupInfo{}, nil
	}
	if err != nil {
		return nil, fmt.Errorf("list backups: %w", err)
	}
	backups := make([]BackupInfo, 0, len(entries))
	for _, entry := range entries {
		if entry.IsDir() || entry.Type()&os.ModeSymlink != 0 || !strings.HasSuffix(entry.Name(), ".zip") {
			continue
		}
		info, err := entry.Info()
		if err != nil {
			return nil, fmt.Errorf("read backup metadata: %w", err)
		}
		backups = append(backups, BackupInfo{Name: entry.Name(), Size: info.Size(), Created: info.ModTime()})
	}
	sort.Slice(backups, func(i, j int) bool { return backups[i].Created.After(backups[j].Created) })
	return backups, nil
}

func (c *Core) DeleteBackup(name string) error {
	path, err := c.backupPath(name)
	if err != nil {
		return err
	}
	if err := os.Remove(path); err != nil {
		return fmt.Errorf("delete backup: %w", err)
	}
	return nil
}

func (c *Core) RestoreBackup(name string) error {
	c.backupMu.Lock()
	defer c.backupMu.Unlock()
	if c.Snapshot().Running {
		return errors.New("stop the server before restoring a backup")
	}
	path, err := c.backupPath(name)
	if err != nil {
		return err
	}
	archive, err := zip.OpenReader(path)
	if err != nil {
		return fmt.Errorf("open backup: %w", err)
	}
	defer archive.Close()
	if len(archive.File) == 0 {
		return errors.New("backup is empty")
	}
	var total uint64
	allWorldsPrefix := true
	hasLevelDat := false
	for _, item := range archive.File {
		if item.Name == "" || strings.HasPrefix(item.Name, "/") || strings.Contains(item.Name, "\\") {
			return errors.New("backup contains an unsafe path")
		}
		clean := filepath.Clean(filepath.FromSlash(item.Name))
		if clean == "." || clean == ".." || strings.HasPrefix(clean, ".."+string(os.PathSeparator)) || filepath.IsAbs(clean) {
			return errors.New("backup contains an unsafe path")
		}
		if !strings.HasPrefix(filepath.ToSlash(clean), "worlds/") {
			allWorldsPrefix = false
		}
		if item.UncompressedSize64 > maxRestoreBytes-total {
			return errors.New("backup is too large")
		}
		total += item.UncompressedSize64
		if filepath.Base(clean) == "level.dat" {
			hasLevelDat = true
		}
	}
	if !hasLevelDat {
		return errors.New("backup does not contain a world level.dat")
	}
	tmp, err := os.MkdirTemp(c.dir, "restore_")
	if err != nil {
		return fmt.Errorf("create restore staging directory: %w", err)
	}
	defer os.RemoveAll(tmp)

	for _, item := range archive.File {
		name := filepath.Clean(filepath.FromSlash(item.Name))
		if name == "." || name == "" || filepath.IsAbs(name) || strings.HasPrefix(name, ".."+string(os.PathSeparator)) || name == ".." {
			return errors.New("backup contains an unsafe path")
		}
		if item.Mode()&os.ModeSymlink != 0 || (!item.Mode().IsRegular() && !item.Mode().IsDir()) {
			return errors.New("backup contains an unsupported file type")
		}
		target := filepath.Join(tmp, name)
		rel, err := filepath.Rel(tmp, target)
		if err != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(os.PathSeparator)) {
			return errors.New("backup contains an unsafe path")
		}
		if item.FileInfo().IsDir() {
			if err := os.MkdirAll(target, 0o755); err != nil {
				return fmt.Errorf("extract backup directory: %w", err)
			}
			continue
		}
		if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
			return fmt.Errorf("create restore directory: %w", err)
		}
		src, err := item.Open()
		if err != nil {
			return fmt.Errorf("read backup file: %w", err)
		}
		mode := item.Mode().Perm() & 0o666
		if mode == 0 {
			mode = 0o644
		}
		dst, err := os.OpenFile(target, os.O_WRONLY|os.O_CREATE|os.O_EXCL, mode)
		if err != nil {
			_ = src.Close()
			return fmt.Errorf("create restored file: %w", err)
		}
		_, copyErr := io.Copy(dst, io.LimitReader(src, int64(item.UncompressedSize64)+1))
		closeDstErr, closeSrcErr := dst.Close(), src.Close()
		if copyErr != nil || closeDstErr != nil || closeSrcErr != nil {
			return errors.New("failed to extract backup file")
		}
	}

	source := tmp
	if allWorldsPrefix {
		source = filepath.Join(tmp, "worlds")
	}
	worlds := filepath.Join(c.dir, "worlds")
	old := ""
	if _, err := os.Stat(worlds); err == nil {
		old = filepath.Join(c.dir, "worlds_pre_restore_"+time.Now().Format("20060102_150405.000000000"))
		if err := os.Rename(worlds, old); err != nil {
			return fmt.Errorf("preserve current world: %w", err)
		}
	} else if !errors.Is(err, os.ErrNotExist) {
		return fmt.Errorf("inspect current world: %w", err)
	}
	if err := os.Rename(source, worlds); err != nil {
		if old != "" {
			_ = os.Rename(old, worlds)
		}
		return fmt.Errorf("install restored world: %w", err)
	}
	return nil
}

func (c *Core) backupPath(name string) (string, error) {
	if name == "" || filepath.Base(name) != name || strings.ContainsAny(name, `/\`) || !strings.HasSuffix(name, ".zip") {
		return "", errors.New("invalid backup name")
	}
	path := filepath.Join(c.backupDirectory(), name)
	info, err := os.Lstat(path)
	if err != nil {
		return "", fmt.Errorf("find backup: %w", err)
	}
	if !info.Mode().IsRegular() {
		return "", errors.New("backup is not a regular file")
	}
	return path, nil
}

func (c *Core) log(line string) {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.logLocked(line)
}

func (c *Core) logLocked(line string) {
	c.logs = append(c.logs, line)
	if len(c.logs) > maxLogLines {
		c.logs = append([]string(nil), c.logs[len(c.logs)-maxLogLines:]...)
	}
}

func ResolveDirectory(home, servers, instance string) (string, error) {
	if instance == "" || instance == "default" {
		return filepath.Abs(home)
	}
	if filepath.Base(instance) != instance || instance == "." || instance == ".." {
		return "", errors.New("unsafe server instance name")
	}
	base, err := filepath.Abs(servers)
	if err != nil {
		return "", err
	}
	candidate := filepath.Join(base, instance)
	if info, err := os.Lstat(candidate); err == nil && info.Mode()&os.ModeSymlink != 0 {
		return "", errors.New("server instance cannot be a symlink")
	}
	return filepath.Abs(candidate)
}

func ensureInstallDirectory(root, directory string) error {
	root, err := filepath.Abs(root)
	if err != nil {
		return err
	}
	directory, err = filepath.Abs(directory)
	if err != nil {
		return err
	}
	rel, err := filepath.Rel(root, directory)
	if err != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(os.PathSeparator)) {
		return errors.New("engine archive path escapes the server directory")
	}
	rootInfo, err := os.Stat(root)
	if err != nil {
		return err
	}
	if !rootInfo.IsDir() {
		return errors.New("server directory is not a directory")
	}
	current := root
	if rel == "." {
		return nil
	}
	for _, part := range strings.Split(rel, string(os.PathSeparator)) {
		current = filepath.Join(current, part)
		info, err := os.Lstat(current)
		if errors.Is(err, os.ErrNotExist) {
			if err := os.Mkdir(current, 0o755); err != nil && !errors.Is(err, os.ErrExist) {
				return err
			}
			info, err = os.Lstat(current)
		}
		if err != nil {
			return err
		}
		if info.Mode()&os.ModeSymlink != 0 || !info.IsDir() {
			return fmt.Errorf("unsafe engine destination directory %s", current)
		}
	}
	return nil
}

func GetProperty(dir, key, fallback string) string {
	data, err := os.ReadFile(filepath.Join(dir, "server.properties"))
	if err != nil {
		return fallback
	}
	for _, line := range strings.Split(string(data), "\n") {
		if value, ok := strings.CutPrefix(line, key+"="); ok {
			return strings.TrimSpace(value)
		}
	}
	return fallback
}

var propertyRules = map[string]func(string) error{
	"server-name": func(value string) error {
		if strings.TrimSpace(value) == "" || strings.Contains(value, ";") {
			return errors.New("server name must be non-empty and cannot contain ';'")
		}
		return nil
	},
	"server-port":                     validateInteger(1, 65535),
	"server-portv6":                   validateInteger(1, 65535),
	"tick-distance":                   validateInteger(4, 12),
	"view-distance":                   validateInteger(5, 64),
	"player-idle-timeout":             validateInteger(0, 1440),
	"max-threads":                     validateInteger(0, 256),
	"compression-threshold":           validateInteger(0, 65535),
	"max-players":                     validateInteger(1, 1000),
	"gamemode":                        validateChoice("survival", "creative", "adventure"),
	"difficulty":                      validateChoice("peaceful", "easy", "normal", "hard"),
	"level-type":                      validateChoice("DEFAULT", "FLAT", "LEGACY"),
	"default-player-permission-level": validateChoice("visitor", "member", "operator"),
	"online-mode":                     validateBoolean,
	"allow-list":                      validateBoolean,
	"allow-cheats":                    validateBoolean,
}

var propertyKeys = []string{
	"server-name", "server-port", "server-portv6", "tick-distance", "view-distance",
	"player-idle-timeout", "max-threads", "compression-threshold", "max-players",
	"gamemode", "difficulty", "level-type", "level-seed", "default-player-permission-level",
	"online-mode", "allow-list", "allow-cheats",
}

var playerNamePattern = regexp.MustCompile(`^[A-Za-z0-9_ ]{1,32}$`)

type AllowlistEntry struct {
	Name               string `json:"name"`
	XUID               string `json:"xuid,omitempty"`
	IgnoresPlayerLimit bool   `json:"ignoresPlayerLimit,omitempty"`
}

func validateInteger(minimum, maximum int) func(string) error {
	return func(value string) error {
		n, err := strconv.Atoi(value)
		if err != nil {
			return errors.New("must be a whole number")
		}
		if n < minimum || n > maximum {
			return fmt.Errorf("must be between %d and %d", minimum, maximum)
		}
		return nil
	}
}

func validateChoice(choices ...string) func(string) error {
	allowed := make(map[string]bool, len(choices))
	for _, choice := range choices {
		allowed[choice] = true
	}
	return func(value string) error {
		if !allowed[value] {
			return fmt.Errorf("must be one of: %s", strings.Join(choices, ", "))
		}
		return nil
	}
}

func validateBoolean(value string) error {
	if value != "true" && value != "false" {
		return errors.New("must be true or false")
	}
	return nil
}

func (c *Core) Properties() map[string]string {
	properties := make(map[string]string, len(propertyKeys))
	for _, key := range propertyKeys {
		properties[key] = GetProperty(c.dir, key, "")
	}
	return properties
}

func (c *Core) SetProperties(changes map[string]string) error {
	if len(changes) == 0 {
		return errors.New("no properties supplied")
	}
	for key, value := range changes {
		if strings.ContainsAny(key, "=\r\n") || strings.ContainsAny(value, "\r\n") {
			return fmt.Errorf("%s contains an invalid line break or separator", key)
		}
		if !isEditableProperty(key) {
			return fmt.Errorf("property %q is not editable in the Go dashboard", key)
		}
		if validate := propertyRules[key]; validate != nil {
			if err := validate(value); err != nil {
				return fmt.Errorf("%s: %w", key, err)
			}
		}
	}
	path := filepath.Join(c.dir, "server.properties")
	data, err := os.ReadFile(path)
	if err != nil {
		return fmt.Errorf("read server.properties: %w", err)
	}
	lines := strings.Split(strings.TrimSuffix(string(data), "\n"), "\n")
	if len(data) == 0 {
		lines = []string{}
	}
	remaining := make(map[string]string, len(changes))
	for key, value := range changes {
		remaining[key] = value
	}
	for i, line := range lines {
		key, _, ok := strings.Cut(line, "=")
		if !ok {
			continue
		}
		if value, found := remaining[key]; found {
			lines[i] = key + "=" + value
			delete(remaining, key)
		}
	}
	for key, value := range remaining {
		lines = append(lines, key+"="+value)
	}
	content := []byte(strings.Join(lines, "\n") + "\n")
	mode := os.FileMode(0o600)
	if info, err := os.Stat(path); err == nil {
		mode = info.Mode().Perm()
	}
	tmp, err := os.CreateTemp(c.dir, ".server.properties-*.tmp")
	if err != nil {
		return fmt.Errorf("create temporary properties file: %w", err)
	}
	tmpPath := tmp.Name()
	defer os.Remove(tmpPath)
	if err := tmp.Chmod(mode); err != nil {
		_ = tmp.Close()
		return fmt.Errorf("set properties permissions: %w", err)
	}
	if _, err := tmp.Write(content); err != nil {
		_ = tmp.Close()
		return fmt.Errorf("write properties: %w", err)
	}
	if err := tmp.Sync(); err != nil {
		_ = tmp.Close()
		return fmt.Errorf("sync properties: %w", err)
	}
	if err := tmp.Close(); err != nil {
		return fmt.Errorf("close properties: %w", err)
	}
	if err := os.Rename(tmpPath, path); err != nil {
		return fmt.Errorf("replace server.properties: %w", err)
	}
	return nil
}

func isEditableProperty(key string) bool {
	for _, editable := range propertyKeys {
		if key == editable {
			return true
		}
	}
	return false
}

func (c *Core) ListAllowlist() ([]AllowlistEntry, error) {
	data, err := os.ReadFile(filepath.Join(c.dir, "allowlist.json"))
	if errors.Is(err, os.ErrNotExist) {
		return []AllowlistEntry{}, nil
	}
	if err != nil {
		return nil, fmt.Errorf("read allowlist: %w", err)
	}
	var entries []AllowlistEntry
	if err := json.Unmarshal(data, &entries); err != nil {
		return nil, fmt.Errorf("parse allowlist: %w", err)
	}
	sort.Slice(entries, func(i, j int) bool {
		return strings.ToLower(entries[i].Name) < strings.ToLower(entries[j].Name)
	})
	return entries, nil
}

func (c *Core) ChangeAllowlist(name, action string) error {
	if !playerNamePattern.MatchString(name) || strings.TrimSpace(name) != name {
		return errors.New("player name must be 1-32 letters, numbers, spaces, or underscores")
	}
	if action != "add" && action != "remove" {
		return errors.New("allowlist action must be add or remove")
	}
	if c.Snapshot().Running {
		return c.Send("allowlist " + action + " " + strconv.Quote(name))
	}
	entries, err := c.ListAllowlist()
	if err != nil {
		return err
	}
	found := false
	filtered := make([]AllowlistEntry, 0, len(entries)+1)
	for _, entry := range entries {
		if strings.EqualFold(entry.Name, name) {
			found = true
			if action == "remove" {
				continue
			}
		}
		filtered = append(filtered, entry)
	}
	if action == "add" && !found {
		filtered = append(filtered, AllowlistEntry{Name: name})
	}
	data, err := json.MarshalIndent(filtered, "", "  ")
	if err != nil {
		return fmt.Errorf("encode allowlist: %w", err)
	}
	data = append(data, '\n')
	path := filepath.Join(c.dir, "allowlist.json")
	tmp, err := os.CreateTemp(c.dir, ".allowlist-*.tmp")
	if err != nil {
		return fmt.Errorf("create temporary allowlist: %w", err)
	}
	tmpPath := tmp.Name()
	defer os.Remove(tmpPath)
	if err := tmp.Chmod(0o600); err != nil {
		_ = tmp.Close()
		return fmt.Errorf("set allowlist permissions: %w", err)
	}
	if _, err := tmp.Write(data); err != nil {
		_ = tmp.Close()
		return fmt.Errorf("write allowlist: %w", err)
	}
	if err := tmp.Sync(); err != nil {
		_ = tmp.Close()
		return fmt.Errorf("sync allowlist: %w", err)
	}
	if err := tmp.Close(); err != nil {
		return fmt.Errorf("close allowlist: %w", err)
	}
	if err := os.Rename(tmpPath, path); err != nil {
		return fmt.Errorf("replace allowlist: %w", err)
	}
	return nil
}
