package web

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/toranlinux-droid/bedrockforge/internal/server"
)

func TestAPIRequiresAuthenticatedSession(t *testing.T) {
	panel, err := New(server.New(t.TempDir(), false), "safe-test-pin")
	if err != nil {
		t.Fatal(err)
	}
	request := httptest.NewRequest(http.MethodGet, "/api/status", nil)
	request.Header.Set("X-BF", "1")
	response := httptest.NewRecorder()
	panel.Handler().ServeHTTP(response, request)
	if response.Code != http.StatusUnauthorized {
		t.Fatalf("status code = %d, want %d", response.Code, http.StatusUnauthorized)
	}
}

func TestLoginCreatesSession(t *testing.T) {
	panel, err := New(server.New(t.TempDir(), false), "safe-test-pin")
	if err != nil {
		t.Fatal(err)
	}
	form := url.Values{"pin": {"safe-test-pin"}}
	request := httptest.NewRequest(http.MethodPost, "/login", strings.NewReader(form.Encode()))
	request.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	response := httptest.NewRecorder()
	panel.Handler().ServeHTTP(response, request)
	if response.Code != http.StatusSeeOther {
		t.Fatalf("login status = %d, want %d", response.Code, http.StatusSeeOther)
	}
	cookies := response.Result().Cookies()
	if len(cookies) != 1 || cookies[0].Name != sessionCookie || !cookies[0].HttpOnly {
		t.Fatalf("expected HttpOnly session cookie, got %#v", cookies)
	}

	statusRequest := httptest.NewRequest(http.MethodGet, "/api/status", nil)
	statusRequest.Header.Set("X-BF", "1")
	statusRequest.AddCookie(cookies[0])
	statusResponse := httptest.NewRecorder()
	panel.Handler().ServeHTTP(statusResponse, statusRequest)
	if statusResponse.Code != http.StatusOK {
		t.Fatalf("authenticated status code = %d, want %d", statusResponse.Code, http.StatusOK)
	}
}

func TestConfigAndAllowlistEndpoints(t *testing.T) {
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, "server.properties"), []byte("server-name=Bedrock Server\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	panel, err := New(server.New(dir, false), "safe-test-pin")
	if err != nil {
		t.Fatal(err)
	}
	login := httptest.NewRequest(http.MethodPost, "/login", strings.NewReader(url.Values{"pin": {"safe-test-pin"}}.Encode()))
	login.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	loginResponse := httptest.NewRecorder()
	panel.Handler().ServeHTTP(loginResponse, login)
	if loginResponse.Code != http.StatusSeeOther {
		t.Fatalf("login status = %d, want %d", loginResponse.Code, http.StatusSeeOther)
	}
	cookie := loginResponse.Result().Cookies()[0]

	pageRequest := httptest.NewRequest(http.MethodGet, "/", nil)
	pageRequest.AddCookie(cookie)
	pageResponse := httptest.NewRecorder()
	panel.Handler().ServeHTTP(pageResponse, pageRequest)
	if pageResponse.Code != http.StatusOK ||
		!strings.Contains(pageResponse.Body.String(), "Install engine") ||
		!strings.Contains(pageResponse.Body.String(), `id="online-mode"`) ||
		!strings.Contains(pageResponse.Body.String(), `id="allow-list"`) ||
		!strings.Contains(pageResponse.Body.String(), `id="allow-cheats"`) {
		t.Fatalf("dashboard did not render engine installation controls: status %d", pageResponse.Code)
	}

	request := httptest.NewRequest(http.MethodPost, "/api/config", strings.NewReader(`{"properties":{"server-name":"Test Server","max-players":"16","online-mode":"true","allow-list":"true","allow-cheats":"false"}}`))
	request.Header.Set("X-BF", "1")
	request.Header.Set("Content-Type", "application/json")
	request.AddCookie(cookie)
	response := httptest.NewRecorder()
	panel.Handler().ServeHTTP(response, request)
	if response.Code != http.StatusOK {
		t.Fatalf("config update status = %d, want %d: %s", response.Code, http.StatusOK, response.Body.String())
	}
	properties := server.New(dir, false).Properties()["server-name"]
	if properties != "Test Server" {
		t.Fatalf("server-name = %q, want %q", properties, "Test Server")
	}
	settings := server.New(dir, false).Properties()
	if settings["online-mode"] != "true" || settings["allow-list"] != "true" || settings["allow-cheats"] != "false" {
		t.Fatalf("boolean server properties were not saved: %#v", settings)
	}

	request = httptest.NewRequest(http.MethodPost, "/api/allowlist", strings.NewReader(`{"action":"add","name":"Player One"}`))
	request.Header.Set("X-BF", "1")
	request.Header.Set("Content-Type", "application/json")
	request.AddCookie(cookie)
	response = httptest.NewRecorder()
	panel.Handler().ServeHTTP(response, request)
	if response.Code != http.StatusOK {
		t.Fatalf("allowlist update status = %d, want %d: %s", response.Code, http.StatusOK, response.Body.String())
	}

	request = httptest.NewRequest(http.MethodGet, "/api/allowlist", nil)
	request.Header.Set("X-BF", "1")
	request.AddCookie(cookie)
	response = httptest.NewRecorder()
	panel.Handler().ServeHTTP(response, request)
	if response.Code != http.StatusOK {
		t.Fatalf("allowlist read status = %d, want %d", response.Code, http.StatusOK)
	}
	var result struct {
		Players []struct {
			Name string `json:"name"`
		} `json:"players"`
	}
	if err := json.Unmarshal(response.Body.Bytes(), &result); err != nil {
		t.Fatal(err)
	}
	if len(result.Players) != 1 || result.Players[0].Name != "Player One" {
		t.Fatalf("unexpected allowlist response: %#v", result.Players)
	}

	request = httptest.NewRequest(http.MethodPost, "/api/engine", strings.NewReader(`{"action":"invalid"}`))
	request.Header.Set("X-BF", "1")
	request.Header.Set("Content-Type", "application/json")
	request.AddCookie(cookie)
	response = httptest.NewRecorder()
	panel.Handler().ServeHTTP(response, request)
	if response.Code != http.StatusBadRequest {
		t.Fatalf("invalid engine action status = %d, want %d", response.Code, http.StatusBadRequest)
	}
}

func TestWeakPINCheck(t *testing.T) {
	for _, pin := range []string{"", "123456", "change-me-to-a-strong-random-pin", "admin"} {
		if !IsWeakPIN(pin) {
			t.Errorf("IsWeakPIN(%q) = false, want true", pin)
		}
	}
	if IsWeakPIN("strong-random-pin-42") {
		t.Fatal("strong PIN classified as weak")
	}
}
