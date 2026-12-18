package main

import (
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
)

func envMap(values map[string]string) func(string) string {
	return func(key string) string { return values[key] }
}

func testConfig(readOnly bool) config {
	return config{
		Listen:    "127.0.0.1:0",
		Upstream:  "http://127.0.0.1:8098",
		TokenFile: "unused",
		ReadOnly:  readOnly,
	}
}

func tempDir(t *testing.T) string {
	t.Helper()
	dir, err := os.MkdirTemp(".", "kwh-test-")
	if err != nil {
		t.Fatalf("mkdir: %v", err)
	}
	t.Cleanup(func() { _ = os.RemoveAll(dir) })
	return dir
}

func writeToken(t *testing.T, content string, perm os.FileMode) string {
	t.Helper()
	dir := tempDir(t)
	path := filepath.Join(dir, "haos.token")
	if err := os.WriteFile(path, []byte(content), perm); err != nil {
		t.Fatalf("write token: %v", err)
	}
	return path
}

func TestIsLoopbackListen(t *testing.T) {
	cases := map[string]bool{
		"127.0.0.1:8097":  true,
		"127.8.9.10:8097": true,
		"[::1]:8097":      true,
		"localhost:8097":  true,
		":8097":           false,
		"0.0.0.0:8097":    false,
		"192.168.1.1:80":  false,
		"[::]:8097":       false,
		"not-an-addr":     false,
	}
	for addr, want := range cases {
		if got := isLoopbackListen(addr); got != want {
			t.Errorf("isLoopbackListen(%q) = %v, want %v", addr, got, want)
		}
	}
}

func TestParseUpstream(t *testing.T) {
	good := []string{"http://homeassistant.local:8098", "https://192.168.1.20:8443/base"}
	for _, raw := range good {
		if _, err := parseUpstream(raw); err != nil {
			t.Errorf("parseUpstream(%q) error: %v", raw, err)
		}
	}
	bad := []string{"", "ftp://host/x", "http://", "http://user:pass@host/x", "://bad"}
	for _, raw := range bad {
		if _, err := parseUpstream(raw); err == nil {
			t.Errorf("parseUpstream(%q) succeeded, want error", raw)
		}
	}
}

func TestParseConfigDefaultsAndOverrides(t *testing.T) {
	cfg, showVersion, err := parseConfig(nil, envMap(nil))
	if err != nil {
		t.Fatalf("defaults: %v", err)
	}
	if showVersion {
		t.Fatal("defaults unexpectedly returned showVersion")
	}
	if cfg.Listen != defaultListen || cfg.Upstream != defaultUpstream || cfg.TokenFile != defaultTokenFile {
		t.Fatalf("unexpected defaults: %+v", cfg)
	}
	if cfg.ReadOnly || cfg.AllowNonLoopback {
		t.Fatalf("unexpected boolean defaults: %+v", cfg)
	}

	cfg, _, err = parseConfig(nil, envMap(map[string]string{
		"KINWEAVE_HAOS_BRIDGE_LISTEN": "localhost:9000",
		"KINWEAVE_HAOS_UPSTREAM":      "http://192.168.1.50:8098",
		"KINWEAVE_HAOS_TOKEN_FILE":    "/tmp/haos.token",
		"KINWEAVE_HAOS_READONLY":      "yes",
	}))
	if err != nil {
		t.Fatalf("env overrides: %v", err)
	}
	if cfg.Listen != "localhost:9000" || cfg.Upstream != "http://192.168.1.50:8098" ||
		cfg.TokenFile != "/tmp/haos.token" || !cfg.ReadOnly {
		t.Fatalf("env overrides not applied: %+v", cfg)
	}

	if _, _, err := parseConfig(nil, envMap(map[string]string{"KINWEAVE_HAOS_READONLY": "maybe"})); err == nil {
		t.Fatal("invalid boolean env must fail")
	}

	if _, _, err := parseConfig([]string{"--listen", "0.0.0.0:8097"}, envMap(nil)); err == nil {
		t.Fatal("non-loopback listen without override must fail")
	}
	if _, _, err := parseConfig(
		[]string{"--listen", "0.0.0.0:8097", "--allow-nonloopback"}, envMap(nil),
	); err != nil {
		t.Fatalf("explicit non-loopback override failed: %v", err)
	}
	if _, _, err := parseConfig([]string{"--upstream", "ftp://host:1"}, envMap(nil)); err == nil {
		t.Fatal("bad upstream scheme must fail")
	}
	if _, showVersion, err := parseConfig([]string{"--version"}, envMap(nil)); err != nil || !showVersion {
		t.Fatalf("--version: showVersion=%v err=%v", showVersion, err)
	}
}

func TestLoadTokenFile(t *testing.T) {
	if _, err := loadTokenFile(writeToken(t, "", 0o600)); err == nil {
		t.Fatal("empty token must fail")
	}
	if _, err := loadTokenFile(writeToken(t, "a b\n", 0o600)); err == nil {
		t.Fatal("token with whitespace must fail")
	}
	token, err := loadTokenFile(writeToken(t, "  abc123\n", 0o600))
	if err != nil {
		t.Fatalf("valid token: %v", err)
	}
	if token != "abc123" {
		t.Fatalf("token = %q, want abc123", token)
	}
	// Readability warning is intentionally non-fatal.
	if _, err := loadTokenFile(writeToken(t, "abc", 0o644)); err != nil {
		t.Fatalf("world-readable token should still load: %v", err)
	}
	if _, err := loadTokenFile(filepath.Join(tempDir(t), "missing")); err == nil {
		t.Fatal("missing token file must fail")
	}
}

func TestHandlerForwardsStableAPIWithInjectedToken(t *testing.T) {
	type seenRequest struct {
		method string
		path   string
		query  string
		body   string
		host   string
		header http.Header
	}
	var mu sync.Mutex
	var seen []seenRequest
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		mu.Lock()
		seen = append(seen, seenRequest{
			method: r.Method, path: r.URL.Path, query: r.URL.RawQuery,
			body: string(body), host: r.Host, header: r.Header.Clone(),
		})
		mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"status":"ok"}`))
	}))
	defer upstream.Close()

	target, err := url.Parse(upstream.URL)
	if err != nil {
		t.Fatal(err)
	}
	cfg := testConfig(false)
	handler := newHandler(cfg, "addon-secret", target)

	request := httptest.NewRequest(
		http.MethodPost,
		"/api/v1/services/light/turn_on?return_response=1",
		strings.NewReader(`{"entity_id":"light.kitchen","brightness_pct":40}`),
	)
	request.Header.Set("Authorization", "Bearer caller-secret")
	request.Header.Set("Cookie", "session=abc")
	request.Header.Set("X-KinWeave-C9-Token", "c9-token")
	request.Header.Set("X-KinWeave-Subject", "member-1")
	request.Header.Set("X-Forwarded-Prefix", "/haos")
	response := httptest.NewRecorder()
	handler.ServeHTTP(response, request)

	if response.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", response.Code, response.Body.String())
	}
	mu.Lock()
	if len(seen) != 1 {
		mu.Unlock()
		t.Fatalf("upstream received %d requests, want 1", len(seen))
	}
	got := seen[0]
	mu.Unlock()

	if got.method != http.MethodPost || got.path != "/api/v1/services/light/turn_on" ||
		got.query != "return_response=1" {
		t.Fatalf("unexpected upstream request: %+v", got)
	}
	if got.body != `{"entity_id":"light.kitchen","brightness_pct":40}` {
		t.Fatalf("body = %q", got.body)
	}
	if got.header.Get("Authorization") != "Bearer addon-secret" {
		t.Fatalf("upstream Authorization = %q", got.header.Get("Authorization"))
	}
	for _, header := range []string{"Cookie", "X-KinWeave-C9-Token", "X-KinWeave-Subject", "X-Forwarded-Prefix"} {
		if got.header.Get(header) != "" {
			t.Fatalf("header %s leaked upstream: %q", header, got.header.Get(header))
		}
	}
	if got.header.Get("X-KinWeave-Bridge") != "haos" {
		t.Fatalf("bridge marker missing: %q", got.header.Get("X-KinWeave-Bridge"))
	}
	if got.host != target.Host {
		t.Fatalf("upstream Host = %q, want %q", got.host, target.Host)
	}
}

func TestHandlerSurfaceAndReadOnly(t *testing.T) {
	upstreamCalls := 0
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		upstreamCalls++
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"status":"ok"}`))
	}))
	defer upstream.Close()
	target, _ := url.Parse(upstream.URL)

	handler := newHandler(testConfig(false), "token", target)
	for _, path := range []string{
		"/ui-api/v1/model",
		"/api/v1/../../ui",
		"/api/v1/%2e%2e/ui",
		"/api/v1/%2fui",
		"/anything",
		"/favicon.svg",
	} {
		rec := httptest.NewRecorder()
		handler.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, path, nil))
		if rec.Code < 400 {
			t.Errorf("GET %s = %d, want rejection", path, rec.Code)
		}
	}
	if upstreamCalls != 0 {
		t.Fatalf("rejected paths reached upstream %d times", upstreamCalls)
	}

	for _, method := range []string{http.MethodGet, http.MethodHead, http.MethodOptions, http.MethodPost} {
		rec := httptest.NewRecorder()
		handler.ServeHTTP(rec, httptest.NewRequest(method, "/api/v1/model", nil))
		if rec.Code != http.StatusOK {
			t.Errorf("%s /api/v1/model (control enabled) = %d, want 200", method, rec.Code)
		}
	}
	before := upstreamCalls
	for _, method := range []string{http.MethodPut, http.MethodPatch, http.MethodDelete} {
		rec := httptest.NewRecorder()
		handler.ServeHTTP(rec, httptest.NewRequest(method, "/api/v1/model", nil))
		if rec.Code != http.StatusMethodNotAllowed {
			t.Errorf("%s = %d, want 405", method, rec.Code)
		}
	}
	if upstreamCalls != before {
		t.Fatal("disallowed methods reached upstream")
	}

	readOnly := newHandler(testConfig(true), "token", target)
	calls := upstreamCalls
	rec := httptest.NewRecorder()
	readOnly.ServeHTTP(rec, httptest.NewRequest(http.MethodPost, "/api/v1/services/light/turn_on", nil))
	if rec.Code != http.StatusMethodNotAllowed {
		t.Fatalf("readonly POST = %d, want 405", rec.Code)
	}
	if upstreamCalls != calls {
		t.Fatal("readonly POST reached upstream")
	}
	rec = httptest.NewRecorder()
	readOnly.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/api/v1/model", nil))
	if rec.Code != http.StatusOK {
		t.Fatalf("readonly GET = %d, want 200", rec.Code)
	}

	// Local liveness endpoints must not hit the add-on.
	calls = upstreamCalls
	for _, path := range []string{"/", "/healthz"} {
		rec = httptest.NewRecorder()
		handler.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, path, nil))
		if rec.Code != http.StatusOK {
			t.Errorf("GET %s = %d, want 200", path, rec.Code)
		}
	}
	if upstreamCalls != calls {
		t.Fatal("local endpoints reached upstream")
	}

	// /health is proxied.
	rec = httptest.NewRecorder()
	handler.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/health", nil))
	if rec.Code != http.StatusOK || upstreamCalls != calls+1 {
		t.Fatalf("GET /health = %d, upstreamCalls delta %d", rec.Code, upstreamCalls-calls)
	}
}

func TestHandlerUpstreamFailureIsSanitized(t *testing.T) {
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {}))
	target, _ := url.Parse(upstream.URL)
	upstream.Close()

	handler := newHandler(testConfig(false), "token", target)
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/api/v1/model", nil))
	if rec.Code != http.StatusBadGateway {
		t.Fatalf("status = %d, want 502", rec.Code)
	}
	body := rec.Body.String()
	if !strings.Contains(body, "upstream_unreachable") {
		t.Fatalf("body = %s", body)
	}
	if strings.Contains(body, target.Host) || strings.Contains(body, "token") {
		t.Fatalf("error response leaked sensitive details: %s", body)
	}
}

func TestWriteJSONContentTypes(t *testing.T) {
	rec := httptest.NewRecorder()
	writeJSON(rec, http.StatusCreated, map[string]string{"hello": "world"})
	if rec.Code != http.StatusCreated {
		t.Fatalf("status = %d", rec.Code)
	}
	if ct := rec.Header().Get("Content-Type"); !strings.HasPrefix(ct, "application/json") {
		t.Fatalf("content type = %q", ct)
	}
	if body := rec.Body.String(); !strings.Contains(body, `"hello":"world"`) {
		t.Fatalf("body = %s", body)
	}
}
