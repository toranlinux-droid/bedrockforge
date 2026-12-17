package main

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"flag"
	"fmt"
	"log"
	"net"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"syscall"
	"time"

	"github.com/toranlinux-droid/bedrockforge/internal/server"
	"github.com/toranlinux-droid/bedrockforge/internal/web"
)

const version = "37.0.0-dev"

func main() {
	headless := flag.Bool("headless", false, "run without a desktop UI")
	showVersion := flag.Bool("version", false, "print version")
	host := flag.String("host", envOr("BEDROCKFORGE_HOST", "127.0.0.1"), "web panel bind address")
	portText := flag.String("port", envOr("BEDROCKFORGE_PORT", "8080"), "web panel port")
	flag.Parse()
	if *showVersion {
		fmt.Println(version)
		return
	}

	home := os.Getenv("BEDROCKFORGE_HOME")
	var err error
	if home == "" {
		home, err = os.Getwd()
		if err != nil {
			log.Fatal(err)
		}
	}
	servers := os.Getenv("BEDROCKFORGE_SERVERS")
	if servers == "" {
		userHome, err := os.UserHomeDir()
		if err != nil {
			log.Fatal(err)
		}
		servers = filepath.Join(userHome, "bedrockforge_servers")
	}
	dir, err := server.ResolveDirectory(home, servers, os.Getenv("BEDROCKFORGE_SERVER"))
	if err != nil {
		log.Fatal(err)
	}

	port, err := strconv.Atoi(*portText)
	if err != nil || port < 1 || port > 65535 {
		log.Fatalf("invalid web panel port %q", *portText)
	}
	pin := os.Getenv("BEDROCKFORGE_PIN")
	generatedPIN := pin == ""
	if generatedPIN {
		pin, err = newPIN()
		if err != nil {
			log.Fatal(err)
		}
	}
	if !isLoopbackHost(*host) && web.IsWeakPIN(pin) {
		log.Fatal("refusing to expose the web panel beyond localhost with a weak PIN; set BEDROCKFORGE_PIN to a strong PIN of at least 6 characters")
	}

	core := server.New(dir, true)
	panel, err := web.New(core, pin)
	if err != nil {
		log.Fatal(err)
	}
	listener, err := net.Listen("tcp", web.Address(*host, port))
	if err != nil {
		log.Fatalf("start web panel: %v", err)
	}
	httpServer := &http.Server{Handler: panel.Handler(), ReadHeaderTimeout: 5 * time.Second}
	go func() {
		if err := httpServer.Serve(listener); err != nil && err != http.ErrServerClosed {
			log.Printf("web panel stopped: %v", err)
		}
	}()
	if core.EngineInstalled() {
		if err := core.Start(); err != nil {
			_ = httpServer.Close()
			log.Fatal(err)
		}
		log.Printf("BedrockForge %s started server in %s", version, dir)
	} else {
		log.Printf("No Bedrock server engine found in %s; install it from the dashboard", dir)
	}
	log.Printf("Web panel listening on http://%s", listener.Addr())
	if generatedPIN {
		log.Printf("Web panel PIN: %s", pin)
	}
	if !*headless {
		browserHost := *host
		if browserHost == "" || browserHost == "0.0.0.0" {
			browserHost = "127.0.0.1"
		} else if browserHost == "::" {
			browserHost = "::1"
		}
		url := "http://" + net.JoinHostPort(browserHost, strconv.Itoa(port))
		if err := openBrowser(url); err != nil {
			log.Printf("Open this address in your browser: %s (%v)", url, err)
		}
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	<-ctx.Done()
	log.Print("Shutting down Bedrock server...")
	core.Shutdown(20 * time.Second)
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = httpServer.Shutdown(shutdownCtx)
}

func envOr(key, fallback string) string {
	if value := os.Getenv(key); value != "" {
		return value
	}
	return fallback
}

func isLoopbackHost(host string) bool {
	if host == "localhost" {
		return true
	}
	ip := net.ParseIP(host)
	return ip != nil && ip.IsLoopback()
}

func newPIN() (string, error) {
	var value [4]byte
	if _, err := rand.Read(value[:]); err != nil {
		return "", err
	}
	return hex.EncodeToString(value[:]), nil
}

func openBrowser(url string) error {
	var name string
	var args []string
	switch runtime.GOOS {
	case "windows":
		name, args = "rundll32", []string{"url.dll,FileProtocolHandler", url}
	case "darwin":
		name, args = "open", []string{url}
	default:
		name, args = "xdg-open", []string{url}
	}
	if strings.TrimSpace(url) == "" {
		return fmt.Errorf("empty URL")
	}
	command := exec.Command(name, args...)
	if err := command.Start(); err != nil {
		return err
	}
	return command.Process.Release()
}
