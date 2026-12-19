"""HTTP entrypoints for the KinWeave Home Assistant bridge.

Two listeners are deliberately separate:

* ``:8099`` (Ingress) serves the responsive web panel and its authenticated-
  by-Home-Assistant UI API.  This port is *not* published to the LAN.
* ``:8098`` (host-mapped) serves the machine API.  Every non-health request
  requires the add-on bearer token.  The OpenWrt bridge is the normal caller.

Both listeners share the same data model, so the panel and KinWeave see exactly
the same entities and service calls.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import signal
import threading
import traceback
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from .config import ADDON_NAME, ADDON_VERSION, Options, load_options, utc_now
from .events import StateEventMonitor
from .ha_client import HAConnectionError, HAError, HAHTTPError, HAHomeClient
from .home_model import HomeModel

WEB_DIR = Path(__file__).resolve().parent / "web"
ENTITY_ID_RE = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
NAME_RE = re.compile(r"^[a-z0-9_]+$")
MAX_BODY_BYTES = 1 << 20

STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/home-core.js": ("home-core.js", "text/javascript; charset=utf-8"),
    "/home-cards.css": ("home-cards.css", "text/css; charset=utf-8"),
    "/mobile": ("mobile.html", "text/html; charset=utf-8"),
    "/mobile.html": ("mobile.html", "text/html; charset=utf-8"),
    "/mobile.js": ("mobile.js", "text/javascript; charset=utf-8"),
    "/mobile.css": ("mobile.css", "text/css; charset=utf-8"),
    "/floorplan.svg": ("floorplan.svg", "image/svg+xml"),
    "/advanced": ("advanced.html", "text/html; charset=utf-8"),
    "/advanced.html": ("advanced.html", "text/html; charset=utf-8"),
    "/advanced.js": ("advanced.js", "text/javascript; charset=utf-8"),
    "/advanced.css": ("advanced.css", "text/css; charset=utf-8"),
    "/favicon.svg": ("favicon.svg", "image/svg+xml"),
}


@dataclass
class Response:
    status: int
    content_type: str
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)


def json_response(
    status: int, obj: Any, headers: dict[str, str] | None = None
) -> Response:
    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return Response(
        status,
        "application/json; charset=utf-8",
        body,
        headers or {},
    )


def error_response(
    status: int,
    code: str,
    message: str | None = None,
    headers: dict[str, str] | None = None,
) -> Response:
    error: dict[str, Any] = {"code": code, "status": status}
    if message:
        error["message"] = message
    return json_response(status, {"status": "error", "error": error}, headers=headers)


def health_response() -> Response:
    return json_response(
        200,
        {
            "status": "ok",
            "name": ADDON_NAME,
            "version": ADDON_VERSION,
            "utc": utc_now(),
        },
    )


def _first(query: dict[str, list[str]], key: str) -> str | None:
    values = query.get(key)
    if not values:
        return None
    return str(values[0])


def _query_bool(
    query: dict[str, list[str]], key: str, default: bool = False
) -> bool:
    raw = _first(query, key)
    if raw is None:
        return default
    raw = raw.strip().lower()
    if raw == "":
        return True
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{key} must be a boolean")


def _query_int(
    query: dict[str, list[str]],
    key: str,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    raw = _first(query, key)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{key} must be an integer") from exc
    if value < minimum or value > maximum:
        raise ValueError(f"{key} must be between {minimum} and {maximum}")
    return value


def _ha_message(body: str) -> str:
    text = body.strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            for key in ("message", "error", "detail"):
                value = parsed.get(key)
                if isinstance(value, str) and value.strip():
                    text = value
                    break
    except ValueError:
        pass
    return text[:300]


def _exception_response(exc: BaseException) -> Response:
    if isinstance(exc, HAHTTPError):
        if exc.status == 400:
            return error_response(
                400, "home_assistant_bad_request", _ha_message(exc.body)
            )
        if exc.status == 404:
            return error_response(404, "home_assistant_not_found", _ha_message(exc.body))
        if exc.status in {401, 403}:
            return error_response(
                502,
                "home_assistant_auth_failed",
                "Home Assistant rejected the add-on credentials",
            )
        return error_response(
            502,
            "home_assistant_error",
            f"Home Assistant returned HTTP {exc.status}: {_ha_message(exc.body)}",
        )
    if isinstance(exc, HAConnectionError):
        return error_response(502, "home_assistant_unreachable", str(exc))
    if isinstance(exc, HAError):
        return error_response(502, "home_assistant_error", str(exc))
    traceback.print_exc()
    return error_response(500, "internal_error")


class Application:
    """Transport-independent API implementation."""

    def __init__(
        self,
        options: Options,
        model: HomeModel,
        monitor: StateEventMonitor | None = None,
    ):
        self.options = options
        self.model = model
        self.monitor = monitor

    # ---- metadata -------------------------------------------------------------

    def info(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "name": ADDON_NAME,
            "version": ADDON_VERSION,
            "title": self.options.title,
            "control_enabled": self.options.allow_control,
            "allowed_domains": sorted(self.options.allowed_domains)
            if self.options.allowed_domains
            else ["*"],
            "features": {
                "model": True,
                "entities": True,
                "services": True,
                "history": True,
                "events": self.monitor is not None,
            },
            "api": {"base_path": "/api/v1", "auth": "bearer"},
            "event_monitor": self.monitor.status()
            if self.monitor is not None
            else {"connected": False, "enabled": False},
        }

    def ui_settings(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "name": ADDON_NAME,
            "version": ADDON_VERSION,
            "title": self.options.title,
            "api_token": self.options.api_token,
            "api_token_source": self.options.token_source,
            "api_port": self.options.api_port,
            "machine_api": {
                "port": self.options.api_port,
                "base_path": "/api/v1",
                "auth": "Authorization: Bearer <token>",
            },
            "allow_control": self.options.allow_control,
            "allowed_domains": sorted(self.options.allowed_domains)
            if self.options.allowed_domains
            else ["*"],
            "event_buffer_size": self.options.event_buffer_size,
            "refresh_seconds": self.options.refresh_seconds,
            "router_service_hint": "https://<router-name>:6443/<service-name>/api/v1",
        }

    # ---- API dispatch ---------------------------------------------------------

    def api(
        self,
        method: str,
        path: str,
        query: dict[str, list[str]],
        body: bytes = b"",
    ) -> Response:
        try:
            return self._api(method, path, query, body)
        except ValueError as exc:
            return error_response(400, "invalid_request", str(exc))

    def _api(
        self,
        method: str,
        path: str,
        query: dict[str, list[str]],
        body: bytes,
    ) -> Response:
        path = path.rstrip("/") or "/"
        if not path.startswith("/api/v1"):
            return error_response(404, "not_found")
        parts = [unquote(part) for part in path.split("/") if part]
        if len(parts) < 2 or parts[0] != "api" or parts[1] != "v1":
            return error_response(404, "not_found")
        route = parts[2:]
        if not route:
            return error_response(404, "not_found")

        if route == ["info"]:
            if method != "GET":
                return self._method_not_allowed("GET")
            return json_response(200, self.info())

        if route == ["model"]:
            if method != "GET":
                return self._method_not_allowed("GET")
            snapshot = self.model.snapshot(force=_query_bool(query, "refresh"))
            return json_response(200, snapshot)

        if route in (["areas"], ["devices"], ["floors"]):
            if method != "GET":
                return self._method_not_allowed("GET")
            snapshot = self.model.snapshot(force=_query_bool(query, "refresh"))
            key = route[0]
            return json_response(
                200,
                {
                    "status": "ok",
                    "generated_at": snapshot.get("generated_at"),
                    "cached": snapshot.get("cached", False),
                    key: snapshot.get(key, []),
                },
            )

        if route[0] == "entities":
            if len(route) == 1:
                if method != "GET":
                    return self._method_not_allowed("GET")
                return self._entities(query)
            entity_id = route[1]
            if not ENTITY_ID_RE.fullmatch(entity_id):
                return error_response(400, "invalid_entity_id")
            if len(route) == 2:
                if method != "GET":
                    return self._method_not_allowed("GET")
                return self._entity(entity_id, query)
            if len(route) == 3 and route[2] == "history":
                if method != "GET":
                    return self._method_not_allowed("GET")
                return self._history(entity_id, query)
            return error_response(404, "not_found")

        if route[0] == "services":
            if len(route) == 1:
                if method != "GET":
                    return self._method_not_allowed("GET")
                return self._services(query)
            domain = route[1]
            if not NAME_RE.fullmatch(domain):
                return error_response(400, "invalid_domain")
            if len(route) == 2:
                if method != "GET":
                    return self._method_not_allowed("GET")
                return self._service_domain(domain, query)
            if len(route) == 3:
                service = route[2]
                if not NAME_RE.fullmatch(service):
                    return error_response(400, "invalid_service")
                if method != "POST":
                    return self._method_not_allowed("POST")
                return self._call_service(domain, service, query, body)
            return error_response(404, "not_found")

        if route[0] == "events":
            if method != "GET":
                return self._method_not_allowed("GET")
            if len(route) == 1:
                return self._events(query)
            if len(route) == 2 and route[1] == "status":
                if self.monitor is None:
                    return json_response(
                        200, {"status": "ok", "monitor": {"connected": False, "enabled": False}}
                    )
                return json_response(200, {"status": "ok", "monitor": self.monitor.status()})
            return error_response(404, "not_found")

        return error_response(404, "not_found")

    @staticmethod
    def _method_not_allowed(allow: str) -> Response:
        return error_response(
            405, "method_not_allowed", headers={"Allow": f"{allow}, OPTIONS"}
        )

    def _entities(self, query: dict[str, list[str]]) -> Response:
        snapshot = self.model.snapshot(force=_query_bool(query, "refresh"))
        rows = snapshot.get("entities", [])
        include_hidden = _query_bool(query, "include_hidden", False)
        include_disabled = _query_bool(query, "include_disabled", False)
        domain = (_first(query, "domain") or "").strip().lower()
        area_id = (_first(query, "area_id") or "").strip()
        device_id = (_first(query, "device_id") or "").strip()
        device_class = (_first(query, "device_class") or "").strip().lower()
        platform = (_first(query, "platform") or "").strip().lower()
        search = (_first(query, "q") or _first(query, "search") or "").strip().lower()
        limit = _query_int(query, "limit", 500, 1, 2000)
        offset = _query_int(query, "offset", 0, 0, 1000000)

        filtered: list[dict[str, Any]] = []
        for row in rows:
            if not include_hidden and row.get("hidden"):
                continue
            if not include_disabled and row.get("disabled"):
                continue
            if domain and row.get("domain") != domain:
                continue
            if area_id and row.get("area_id") != area_id:
                continue
            if device_id and row.get("device_id") != device_id:
                continue
            if device_class and str(row.get("device_class") or "").lower() != device_class:
                continue
            if platform and str(row.get("platform") or "").lower() != platform:
                continue
            if search:
                haystack = " ".join(
                    str(row.get(key) or "")
                    for key in (
                        "entity_id",
                        "name",
                        "device_name",
                        "area_name",
                        "state",
                        "device_class",
                        "platform",
                    )
                ).lower()
                if search not in haystack:
                    continue
            filtered.append(row)
        total = len(filtered)
        return json_response(
            200,
            {
                "status": "ok",
                "generated_at": snapshot.get("generated_at"),
                "cached": snapshot.get("cached", False),
                "total": total,
                "limit": limit,
                "offset": offset,
                "entities": filtered[offset : offset + limit],
            },
        )

    def _entity(self, entity_id: str, query: dict[str, list[str]]) -> Response:
        if not self.model.domain_allowed(entity_id.split(".", 1)[0]):
            return error_response(404, "entity_not_allowed")
        snapshot = self.model.snapshot(force=_query_bool(query, "refresh"))
        for row in snapshot.get("entities", []):
            if row.get("entity_id") == entity_id:
                return json_response(
                    200,
                    {
                        "status": "ok",
                        "generated_at": snapshot.get("generated_at"),
                        "cached": snapshot.get("cached", False),
                        "entity": row,
                    },
                )
        return error_response(404, "entity_not_found")

    def _history(self, entity_id: str, query: dict[str, list[str]]) -> Response:
        if not self.model.domain_allowed(entity_id.split(".", 1)[0]):
            return error_response(403, "domain_not_allowed")
        hours = _query_int(query, "hours", 24, 1, 168)
        history = self.model.client.get_history(entity_id, hours)
        return json_response(
            200,
            {
                "status": "ok",
                "entity_id": entity_id,
                "hours": hours,
                "history": history,
            },
        )

    def _services(self, query: dict[str, list[str]]) -> Response:
        services = self.model.services(force=_query_bool(query, "refresh"))
        domain = (_first(query, "domain") or "").strip().lower()
        if domain:
            if not NAME_RE.fullmatch(domain):
                return error_response(400, "invalid_domain")
            if not self.model.domain_allowed(domain):
                return error_response(403, "domain_not_allowed")
            services = [
                entry for entry in services if entry.get("domain") == domain
            ]
        return json_response(
            200,
            {"status": "ok", "generated_at": utc_now(), "services": services},
        )

    def _service_domain(self, domain: str, query: dict[str, list[str]]) -> Response:
        if not self.model.domain_allowed(domain):
            return error_response(403, "domain_not_allowed")
        services = self.model.services(force=_query_bool(query, "refresh"))
        for entry in services:
            if entry.get("domain") == domain:
                definitions = entry.get("services")
                return json_response(
                    200,
                    {
                        "status": "ok",
                        "generated_at": utc_now(),
                        "domain": domain,
                        "services": definitions if isinstance(definitions, dict) else {},
                    },
                )
        return error_response(404, "domain_not_found")

    def _call_service(
        self,
        domain: str,
        service: str,
        query: dict[str, list[str]],
        body: bytes,
    ) -> Response:
        if not self.options.allow_control:
            return error_response(403, "control_disabled")
        if not self.model.domain_allowed(domain):
            return error_response(403, "domain_not_allowed")
        data: dict[str, Any] = {}
        if body:
            try:
                parsed = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                return error_response(400, "invalid_json")
            if not isinstance(parsed, dict):
                return error_response(400, "invalid_request", "body must be a JSON object")
            data = parsed
        return_response = _query_bool(query, "return_response", False)
        result = self.model.client.call_service(
            domain, service, data, return_response=return_response
        )
        return json_response(
            200,
            {
                "status": "ok",
                "domain": domain,
                "service": service,
                "result": result,
            },
        )

    def _events(self, query: dict[str, list[str]]) -> Response:
        if self.monitor is None:
            return json_response(
                200,
                {
                    "status": "ok",
                    "events": [],
                    "oldest_seq": 0,
                    "latest_seq": 0,
                    "gap": False,
                    "monitor": {"connected": False, "enabled": False},
                },
            )
        since = _query_int(query, "since", 0, 0, 2**63 - 1)
        limit = _query_int(query, "limit", 200, 1, 1000)
        entity_id = (_first(query, "entity_id") or "").strip()
        domain = (_first(query, "domain") or "").strip().lower()
        return json_response(
            200,
            self.monitor.query(
                since=since, limit=limit, entity_id=entity_id, domain=domain
            ),
        )


class BridgeHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple[str, int],
        app: Application,
        mode: str,
        handler: type[BaseHTTPRequestHandler],
    ):
        self.app = app
        self.mode = mode
        super().__init__(address, handler)


class Handler(BaseHTTPRequestHandler):
    server_version = "KinWeaveHA/" + ADDON_VERSION
    sys_version = ""

    # ---- HTTP verbs -----------------------------------------------------------

    def do_GET(self) -> None:
        self._handle("GET")

    def do_HEAD(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")

    def do_OPTIONS(self) -> None:
        self._send_response(
            Response(
                204,
                "application/json; charset=utf-8",
                b"",
                {"Allow": "GET, HEAD, POST, OPTIONS"},
            )
        )

    def do_PUT(self) -> None:
        self._method_not_allowed()

    def do_PATCH(self) -> None:
        self._method_not_allowed()

    def do_DELETE(self) -> None:
        self._method_not_allowed()

    def _method_not_allowed(self) -> None:
        self._send_response(
            error_response(
                405, "method_not_allowed", headers={"Allow": "GET, HEAD, POST, OPTIONS"}
            )
        )

    # ---- dispatch -------------------------------------------------------------

    def _handle(self, method: str) -> None:
        parsed = urlsplit(self.path)
        path = parsed.path or "/"
        query = parse_qs(parsed.query, keep_blank_values=True)
        mode = getattr(self.server, "mode", "api")
        app: Application = getattr(self.server, "app")

        try:
            if path in {"/health", "/healthz"}:
                response = health_response()
            elif mode == "api":
                response = self._handle_api(app, method, path, query)
            else:
                response = self._handle_ui(app, method, path, query)
        except _BodyError as exc:
            response = error_response(exc.status, exc.code, exc.message)
        except Exception as exc:  # noqa: BLE001 - converted into an API error
            response = _exception_response(exc)

        if response.status >= 400:
            print(
                f"[HTTP] {self.address_string()} {method} {path} -> {response.status}",
                flush=True,
            )
        self._send_response(response)

    def _handle_api(
        self,
        app: Application,
        method: str,
        path: str,
        query: dict[str, list[str]],
    ) -> Response:
        if not self._authorized(app):
            return error_response(
                401,
                "unauthorized",
                "missing or invalid bearer token",
                headers={"WWW-Authenticate": 'Bearer realm="kinweave-ha"'},
            )
        body = self._read_body()
        return app.api(method, path, query, body)

    def _handle_ui(
        self,
        app: Application,
        method: str,
        path: str,
        query: dict[str, list[str]],
    ) -> Response:
        normalized = path.rstrip("/") or "/"
        if normalized in STATIC_FILES:
            if method != "GET":
                return error_response(
                    405, "method_not_allowed", headers={"Allow": "GET, HEAD, OPTIONS"}
                )
            filename, content_type = STATIC_FILES[normalized]
            try:
                data = (WEB_DIR / filename).read_bytes()
            except OSError:
                return error_response(404, "not_found")
            return Response(200, content_type, data)
        if normalized.startswith("/ui-api/"):
            if normalized == "/ui-api/v1/settings":
                if method != "GET":
                    return error_response(
                        405, "method_not_allowed", headers={"Allow": "GET, HEAD, OPTIONS"}
                    )
                return json_response(200, app.ui_settings())
            api_path = "/api/" + normalized[len("/ui-api/") :]
            body = self._read_body()
            return app.api(method, api_path, query, body)
        return error_response(404, "not_found")

    def _authorized(self, app: Application) -> bool:
        header = self.headers.get("Authorization", "")
        prefix = "Bearer "
        if not header.startswith(prefix):
            return False
        candidate = header[len(prefix) :].strip()
        return hmac.compare_digest(candidate, app.options.api_token)

    # ---- body / response ------------------------------------------------------

    def _read_body(self) -> bytes:
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            raise _BodyError(411, "length_required", "chunked bodies are not supported")
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            return b""
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise _BodyError(400, "invalid_content_length") from exc
        if length < 0:
            raise _BodyError(400, "invalid_content_length")
        if length > MAX_BODY_BYTES:
            raise _BodyError(413, "body_too_large")
        data = self.rfile.read(length)
        if len(data) != length:
            raise _BodyError(400, "incomplete_body")
        return data

    def _send_response(self, response: Response) -> None:
        self.send_response(response.status)
        self.send_header("Content-Type", response.content_type)
        self.send_header("Content-Length", str(len(response.body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in response.headers.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(response.body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def log_message(self, fmt: str, *args: Any) -> None:
        # The explicit warning above is quieter and never includes query strings.
        return


class _BodyError(Exception):
    def __init__(self, status: int, code: str, message: str | None = None):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(code)


def create_servers(
    app: Application,
    host: str,
    api_port: int,
    ingress_port: int,
) -> tuple[BridgeHTTPServer, BridgeHTTPServer]:
    if api_port == ingress_port:
        raise ValueError("API and Ingress ports must be different")
    api_server = BridgeHTTPServer((host, api_port), app, "api", Handler)
    ui_server = BridgeHTTPServer((host, ingress_port), app, "ui", Handler)
    return api_server, ui_server


def main() -> int:
    options = load_options()
    supervisor_token = os.environ.get("SUPERVISOR_TOKEN", "").strip()
    if not supervisor_token:
        print(
            "[FATAL] SUPERVISOR_TOKEN is missing; check homeassistant_api: true in config.yaml",
            flush=True,
        )
        return 1

    client = HAHomeClient(options.api_base, options.ws_url, supervisor_token)
    model = HomeModel(client, options)
    monitor = StateEventMonitor(
        options.ws_url,
        supervisor_token,
        capacity=options.event_buffer_size,
        allowed_domains=options.allowed_domains,
    )
    app = Application(options, model, monitor)

    try:
        api_server, ui_server = create_servers(
            app, options.bind_addr, options.api_port, options.ingress_port
        )
    except Exception as exc:  # noqa: BLE001 - startup failure should be clear
        print(f"[FATAL] Could not bind HTTP listeners: {exc}", flush=True)
        return 1

    print(f"[INFO] {ADDON_NAME} {ADDON_VERSION}", flush=True)
    print(
        f"[INFO] Ingress UI : http://0.0.0.0:{options.ingress_port} (not published to the LAN)",
        flush=True,
    )
    print(
        f"[INFO] Machine API: http://0.0.0.0:{options.api_port}/api/v1 "
        f"(host port {options.api_port}, bearer token required)",
        flush=True,
    )
    print(f"[INFO] API token source: {options.token_source}", flush=True)
    print(f"[INFO] HA Core API proxy: {options.api_base}", flush=True)
    print(f"[INFO] HA WebSocket proxy: {options.ws_url}", flush=True)
    if options.allowed_domains:
        print(
            f"[INFO] Allowed domains: {', '.join(sorted(options.allowed_domains))}",
            flush=True,
        )
    else:
        print("[INFO] Allowed domains: all", flush=True)
    print(
        f"[INFO] Control enabled: {options.allow_control}; "
        f"event buffer: {options.event_buffer_size}",
        flush=True,
    )

    monitor.start()
    api_thread = threading.Thread(
        target=api_server.serve_forever, name="kinweave-api-http", daemon=True
    )
    ui_thread = threading.Thread(
        target=ui_server.serve_forever, name="kinweave-ui-http", daemon=True
    )
    api_thread.start()
    ui_thread.start()

    stop_event = threading.Event()

    def _request_stop(signum: int, frame: Any) -> None:  # noqa: ARG001
        stop_event.set()

    try:
        signal.signal(signal.SIGTERM, _request_stop)
        signal.signal(signal.SIGINT, _request_stop)
    except ValueError:
        # Signal registration is only possible in the main thread.
        pass

    try:
        while not stop_event.wait(0.5):
            pass
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        monitor.stop()
        api_server.shutdown()
        ui_server.shutdown()
        api_server.server_close()
        ui_server.server_close()
        print("[INFO] KinWeave HA bridge stopped", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
