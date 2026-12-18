// Command kinweave-haos-bridge is the OpenWrt-side bridge between the
// KinWeave service entry and the KinWeave Home Assistant add-on.
//
// The bridge is deliberately small and local:
//
//   - it listens on loopback (the default) and is registered as the backend of
//     a normal kinweave-agent service, so exposure remains the standard
//     single-entry (:6443) + service-registry path;
//   - it injects the add-on's bearer token and strips client credentials and
//     KinWeave identity headers before forwarding;
//   - it only forwards the stable /api/v1 API and /health; the add-on's Ingress
//     UI is never exposed through the router;
//   - it can be put in read-only mode so an approval mistake cannot turn into
//     remote control.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"os/signal"
	"path"
	"strings"
	"syscall"
	"time"
)

const bridgeName = "kinweave-haos-bridge"
const bridgeVersion = "0.1.0"

const (
	defaultListen    = "127.0.0.1:8097"
	defaultUpstream  = "http://homeassistant.local:8098"
	defaultTokenFile = "/etc/kinweave/haos.token"
)

type config struct {
	Listen           string
	Upstream         string
	TokenFile        string
	ReadOnly         bool
	AllowNonLoopback bool
}

func envDefault(getenv func(string) string, key, fallback string) string {
	value := strings.TrimSpace(getenv(key))
	if value == "" {
		return fallback
	}
	return value
}

func envBool(getenv func(string) string, key string, fallback bool) (bool, error) {
	value := strings.ToLower(strings.TrimSpace(getenv(key)))
	switch value {
	case "":
		return fallback, nil
	case "1", "true", "yes", "on":
		return true, nil
	case "0", "false", "no", "off":
		return false, nil
	default:
		return false, fmt.Errorf("%s must be a boolean (got %q)", key, getenv(key))
	}
}

func parseConfig(args []string, getenv func(string) string) (config, bool, error) {
	if getenv == nil {
		getenv = os.Getenv
	}
	readOnlyDefault, err := envBool(getenv, "KINWEAVE_HAOS_READONLY", false)
	if err != nil {
		return config{}, false, err
	}
	allowNonLoopbackDefault, err := envBool(getenv, "KINWEAVE_HAOS_ALLOW_NONLOOPBACK", false)
	if err != nil {
		return config{}, false, err
	}

	fs := flag.NewFlagSet(bridgeName, flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	listen := fs.String("listen", envDefault(getenv, "KINWEAVE_HAOS_BRIDGE_LISTEN", defaultListen),
		"local listen address (loopback by default)")
	upstream := fs.String("upstream", envDefault(getenv, "KINWEAVE_HAOS_UPSTREAM", defaultUpstream),
		"HA add-on machine API base URL")
	tokenFile := fs.String("token-file", envDefault(getenv, "KINWEAVE_HAOS_TOKEN_FILE", defaultTokenFile),
		"file containing the add-on machine API bearer token (0600)")
	readOnly := fs.Bool("readonly", readOnlyDefault,
		"allow GET/HEAD/OPTIONS only; POST service calls are rejected")
	allowNonLoopback := fs.Bool("allow-nonloopback", allowNonLoopbackDefault,
		"allow a non-loopback --listen address (not recommended)")
	showVersion := fs.Bool("version", false, "print version and exit")

	if err := fs.Parse(args); err != nil {
		return config{}, false, err
	}
	if fs.NArg() != 0 {
		return config{}, false, fmt.Errorf("unexpected positional arguments")
	}
	if *showVersion {
		return config{}, true, nil
	}

	cfg := config{
		Listen:           strings.TrimSpace(*listen),
		Upstream:         strings.TrimSpace(*upstream),
		TokenFile:        strings.TrimSpace(*tokenFile),
		ReadOnly:         *readOnly,
		AllowNonLoopback: *allowNonLoopback,
	}
	if cfg.Listen == "" {
		return config{}, false, errors.New("--listen must not be empty")
	}
	if _, _, err := net.SplitHostPort(cfg.Listen); err != nil {
		return config{}, false, fmt.Errorf("invalid --listen %q: %w", cfg.Listen, err)
	}
	if !cfg.AllowNonLoopback && !isLoopbackListen(cfg.Listen) {
		return config{}, false, fmt.Errorf(
			"--listen %q is not a loopback address; pass --allow-nonloopback to override",
			cfg.Listen,
		)
	}
	if cfg.TokenFile == "" {
		return config{}, false, errors.New("--token-file must not be empty")
	}
	if _, err := parseUpstream(cfg.Upstream); err != nil {
		return config{}, false, err
	}
	return cfg, false, nil
}

func isLoopbackListen(addr string) bool {
	host, _, err := net.SplitHostPort(addr)
	if err != nil {
		return false
	}
	if strings.EqualFold(host, "localhost") {
		return true
	}
	ip := net.ParseIP(host)
	return ip != nil && ip.IsLoopback()
}

func parseUpstream(raw string) (*url.URL, error) {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return nil, errors.New("--upstream must not be empty")
	}
	u, err := url.Parse(raw)
	if err != nil {
		return nil, fmt.Errorf("invalid --upstream: %w", err)
	}
	if u.Scheme != "http" && u.Scheme != "https" {
		return nil, fmt.Errorf("invalid --upstream scheme %q (want http or https)", u.Scheme)
	}
	if u.Host == "" {
		return nil, errors.New("--upstream must include a host")
	}
	if u.User != nil {
		return nil, errors.New("--upstream must not embed credentials; use --token-file")
	}
	return u, nil
}

func loadTokenFile(file string) (string, error) {
	if strings.TrimSpace(file) == "" {
		return "", errors.New("token file path is empty")
	}
	data, err := os.ReadFile(file)
	if err != nil {
		return "", fmt.Errorf("read token file: %w", err)
	}
	token := strings.TrimSpace(string(data))
	if token == "" {
		return "", errors.New("token file is empty")
	}
	if strings.ContainsAny(token, " \t\r\n") {
		return "", errors.New("token file must contain a single token without whitespace")
	}
	if info, statErr := os.Stat(file); statErr == nil && info.Mode().Perm()&0o077 != 0 {
		log.Printf("[WARN] token file %s is readable by group/others; chmod 600 is recommended", file)
	}
	return token, nil
}

func stripHopByHop(headers http.Header) {
	for _, name := range []string{
		"Connection", "Keep-Alive", "Proxy-Authenticate", "Proxy-Authorization",
		"Te", "Trailer", "Transfer-Encoding", "Upgrade",
	} {
		headers.Del(name)
	}
}

func writeJSON(w http.ResponseWriter, status int, payload any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(payload)
}

func writeBridgeError(w http.ResponseWriter, status int, code string) {
	writeJSON(w, status, map[string]any{
		"status": "error",
		"error":  map[string]any{"code": code, "status": status},
	})
}

func allowedMethods(readOnly bool) string {
	if readOnly {
		return "GET, HEAD, OPTIONS"
	}
	return "GET, HEAD, POST, OPTIONS"
}

// newHandler builds the request-level security boundary.  It is a normal
// reverse proxy to the add-on but only exposes the machine API surface.
func newHandler(cfg config, token string, upstream *url.URL) http.Handler {
	proxy := httputil.NewSingleHostReverseProxy(upstream)
	// Streaming responses (future SSE/WebSocket-style consumers) must not be
	// buffered by the reverse proxy.
	proxy.FlushInterval = -1

	originalDirector := proxy.Director
	proxy.Director = func(req *http.Request) {
		originalDirector(req)
		// Never let a caller impersonate a KinWeave identity or a service token
		// to the add-on.  The add-on token is injected here and nowhere else.
		for _, header := range []string{
			"Authorization",
			"Cookie",
			"Proxy-Authorization",
			"X-KinWeave-C9-Token",
			"X-KinWeave-Subject",
			"X-KinWeave-Scope",
			"X-KinWeave-Member",
			"X-Forwarded-Prefix",
		} {
			req.Header.Del(header)
		}
		req.Header.Set("Authorization", "Bearer "+token)
		req.Header.Set("X-KinWeave-Bridge", "haos")
		req.Host = upstream.Host
		stripHopByHop(req.Header)
	}

	proxy.ErrorHandler = func(w http.ResponseWriter, _ *http.Request, err error) {
		if errors.Is(err, context.Canceled) {
			return
		}
		log.Printf("[WARN] add-on upstream request failed: %v", err)
		writeBridgeError(w, http.StatusBadGateway, "upstream_unreachable")
	}

	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		escaped := strings.ToLower(r.URL.EscapedPath())
		if escaped == "" {
			escaped = "/"
		}
		if strings.Contains(escaped, "..") ||
			strings.Contains(escaped, "%2e") ||
			strings.Contains(escaped, "%2f") ||
			strings.Contains(escaped, "%5c") ||
			strings.Contains(r.URL.Path, "\\") {
			writeBridgeError(w, http.StatusBadRequest, "invalid_path")
			return
		}

		cleanPath := path.Clean(r.URL.Path)
		switch {
		case cleanPath == "/healthz":
			if r.Method != http.MethodGet && r.Method != http.MethodHead {
				w.Header().Set("Allow", allowedMethods(cfg.ReadOnly))
				writeBridgeError(w, http.StatusMethodNotAllowed, "method_not_allowed")
				return
			}
			writeJSON(w, http.StatusOK, map[string]any{
				"status":   "ok",
				"service":  bridgeName,
				"version":  bridgeVersion,
				"readonly": cfg.ReadOnly,
			})
			return
		case cleanPath == "/":
			if r.Method != http.MethodGet && r.Method != http.MethodHead {
				w.Header().Set("Allow", allowedMethods(cfg.ReadOnly))
				writeBridgeError(w, http.StatusMethodNotAllowed, "method_not_allowed")
				return
			}
			writeJSON(w, http.StatusOK, map[string]any{
				"service":  bridgeName,
				"version":  bridgeVersion,
				"readonly": cfg.ReadOnly,
				"api":      "/api/v1",
			})
			return
		case cleanPath == "/health" || strings.HasPrefix(cleanPath, "/api/v1/"):
			// Forwarded to the add-on.
		default:
			writeBridgeError(w, http.StatusNotFound, "not_found")
			return
		}

		switch r.Method {
		case http.MethodGet, http.MethodHead, http.MethodOptions:
			// always allowed
		case http.MethodPost:
			if cfg.ReadOnly {
				w.Header().Set("Allow", allowedMethods(cfg.ReadOnly))
				writeBridgeError(w, http.StatusMethodNotAllowed, "read_only")
				return
			}
		default:
			w.Header().Set("Allow", allowedMethods(cfg.ReadOnly))
			writeBridgeError(w, http.StatusMethodNotAllowed, "method_not_allowed")
			return
		}

		proxy.ServeHTTP(w, r)
	})
}

func run(cfg config) error {
	token, err := loadTokenFile(cfg.TokenFile)
	if err != nil {
		return err
	}
	upstream, err := parseUpstream(cfg.Upstream)
	if err != nil {
		return err
	}
	listener, err := net.Listen("tcp", cfg.Listen)
	if err != nil {
		return fmt.Errorf("listen %s: %w", cfg.Listen, err)
	}
	server := &http.Server{
		Handler:           newHandler(cfg, token, upstream),
		ReadHeaderTimeout: 10 * time.Second,
		IdleTimeout:       120 * time.Second,
	}

	errCh := make(chan error, 1)
	go func() {
		errCh <- server.Serve(listener)
	}()

	log.Printf(
		"[INFO] %s %s listening on %s (upstream %s://%s, readonly=%v)",
		bridgeName, bridgeVersion, listener.Addr().String(),
		upstream.Scheme, upstream.Host, cfg.ReadOnly,
	)

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()

	select {
	case <-ctx.Done():
		shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		if err := server.Shutdown(shutdownCtx); err != nil {
			return err
		}
		return nil
	case err := <-errCh:
		if errors.Is(err, http.ErrServerClosed) {
			return nil
		}
		return err
	}
}

func main() {
	cfg, showVersion, err := parseConfig(os.Args[1:], os.Getenv)
	if err != nil {
		fmt.Fprintln(os.Stderr, bridgeName+":", err)
		os.Exit(2)
	}
	if showVersion {
		fmt.Println(bridgeName, bridgeVersion)
		return
	}
	if err := run(cfg); err != nil {
		fmt.Fprintln(os.Stderr, bridgeName+":", err)
		os.Exit(1)
	}
}
