"""Home Assistant Core access through the Supervisor proxy.

Only the Python standard library is used so the add-on image needs no package
installation step.  Two access paths are required:

* REST (``http://supervisor/core/api``) for live states, services, history and
  service calls.
* WebSocket (``ws://supervisor/core/websocket``) for the area/device/entity
  registries, which are not exposed by the REST API.

The base URLs and token can be overridden for tests.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import socket
import ssl
import struct
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote, urlsplit


class HAError(RuntimeError):
    """Base class for Home Assistant access errors."""


class HAHTTPError(HAError):
    """A non-2xx response from the Home Assistant REST proxy."""

    def __init__(self, status: int, body: str):
        self.status = status
        self.body = body
        super().__init__(f"Home Assistant API returned HTTP {status}")


class HAConnectionError(HAError):
    """The Supervisor proxy could not be reached."""


class HAWebSocket:
    """Small RFC 6455 client for the Supervisor's HA WebSocket proxy."""

    def __init__(self, ws_url: str, token: str, timeout: float = 10.0):
        parsed = urlsplit(ws_url)
        if parsed.scheme not in {"ws", "wss"}:
            raise HAError(f"unsupported WebSocket scheme: {parsed.scheme!r}")
        if not parsed.hostname:
            raise HAError("WebSocket URL has no host")
        self._secure = parsed.scheme == "wss"
        self._host = parsed.hostname
        self._port = parsed.port or (443 if self._secure else 80)
        self._host_header = parsed.netloc.rsplit("@", 1)[-1]
        resource = parsed.path or "/"
        if parsed.query:
            resource += "?" + parsed.query
        self._resource = resource
        self._token = token
        self.timeout = timeout
        self.sock: socket.socket | None = None
        self._recv_buffer = b""
        self._next_id = 1

    def __enter__(self) -> "HAWebSocket":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    # ---- connection / framing -------------------------------------------------

    def connect(self) -> None:
        raw_sock = socket.create_connection((self._host, self._port), timeout=self.timeout)
        if self._secure:
            context = ssl.create_default_context()
            sock = context.wrap_socket(raw_sock, server_hostname=self._host)
        else:
            sock = raw_sock
        sock.settimeout(self.timeout)
        self._recv_buffer = b""
        try:
            key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
            request = (
                f"GET {self._resource} HTTP/1.1\r\n"
                f"Host: {self._host_header}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n"
                "\r\n"
            ).encode("ascii")
            sock.sendall(request)
            headers, remainder = self._read_http_headers(sock)
            status = headers.split(b"\r\n", 1)[0]
            if b" 101 " not in status:
                raise HAError(
                    "WebSocket upgrade failed: " + status.decode("latin1", "replace")
                )

            header_map: dict[str, str] = {}
            for line in headers.decode("latin1", "replace").split("\r\n")[1:]:
                if ":" in line:
                    name, value = line.split(":", 1)
                    header_map[name.strip().lower()] = value.strip()
            expected = base64.b64encode(
                hashlib.sha1(
                    (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")
                ).digest()
            ).decode("ascii")
            actual = header_map.get("sec-websocket-accept")
            if actual != expected:
                raise HAError("WebSocket Sec-WebSocket-Accept verification failed")

            self.sock = sock
            self._recv_buffer = remainder

            first = self.recv_json()
            if first.get("type") == "auth_required":
                self.send_json({"type": "auth", "access_token": self._token})
                auth = self.recv_json()
            else:
                auth = first
            if auth.get("type") != "auth_ok":
                raise HAError(
                    "Home Assistant WebSocket authentication failed: "
                    + str(auth.get("message") or auth.get("type") or "unknown error")
                )
        except Exception:
            self.sock = None
            try:
                sock.close()
            except OSError:
                pass
            raise

    @staticmethod
    def _read_http_headers(sock: socket.socket) -> tuple[bytes, bytes]:
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = sock.recv(4096)
            if not chunk:
                raise HAConnectionError("Connection closed during WebSocket handshake")
            data += chunk
            if len(data) > 65536:
                raise HAError("WebSocket handshake headers too large")
        head, rest = data.split(b"\r\n\r\n", 1)
        return head + b"\r\n\r\n", rest

    def _read_exact(self, count: int) -> bytes:
        if self.sock is None:
            raise HAError("WebSocket is not connected")
        while len(self._recv_buffer) < count:
            chunk = self.sock.recv(max(4096, count - len(self._recv_buffer)))
            if not chunk:
                raise HAConnectionError("WebSocket connection closed")
            self._recv_buffer += chunk
        out = self._recv_buffer[:count]
        self._recv_buffer = self._recv_buffer[count:]
        return out

    def _recv_frame(self) -> tuple[bool, int, bytes]:
        b1, b2 = self._read_exact(2)
        fin = bool(b1 & 0x80)
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        length = b2 & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._read_exact(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._read_exact(8))[0]
        mask = self._read_exact(4) if masked else None
        payload = self._read_exact(length)
        if mask:
            payload = bytes(byte ^ mask[i % 4] for i, byte in enumerate(payload))
        return fin, opcode, payload

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        if self.sock is None:
            raise HAError("WebSocket is not connected")
        mask = secrets.token_bytes(4)
        first = 0x80 | (opcode & 0x0F)
        size = len(payload)
        if size < 126:
            header = bytes([first, 0x80 | size])
        elif size <= 0xFFFF:
            header = bytes([first, 0x80 | 126]) + struct.pack("!H", size)
        else:
            header = bytes([first, 0x80 | 127]) + struct.pack("!Q", size)
        masked = bytes(byte ^ mask[i % 4] for i, byte in enumerate(payload))
        self.sock.sendall(header + mask + masked)

    def send_json(self, obj: dict[str, Any]) -> None:
        self._send_frame(0x1, json.dumps(obj, separators=(",", ":")).encode("utf-8"))

    def recv_json(self) -> dict[str, Any]:
        parts: list[bytes] = []
        expecting_continuation = False
        while True:
            fin, opcode, payload = self._recv_frame()
            if opcode == 0x8:
                raise HAConnectionError("Home Assistant closed the WebSocket connection")
            if opcode == 0x9:
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:
                continue
            if opcode == 0x1:
                parts = [payload]
                expecting_continuation = not fin
                if fin:
                    message = json.loads(payload.decode("utf-8"))
                    if not isinstance(message, dict):
                        raise HAError("WebSocket message is not a JSON object")
                    return message
                continue
            if opcode == 0x0 and expecting_continuation:
                parts.append(payload)
                if fin:
                    message = json.loads(b"".join(parts).decode("utf-8"))
                    if not isinstance(message, dict):
                        raise HAError("WebSocket message is not a JSON object")
                    return message
                continue
            if opcode == 0x2:
                # Binary messages are not part of the Home Assistant API.
                raise HAError("unexpected binary WebSocket message")

    # ---- protocol helpers -----------------------------------------------------

    def command(self, command_type: str, **kwargs: Any) -> Any:
        command_id = self._next_id
        self._next_id += 1
        self.send_json({"id": command_id, "type": command_type, **kwargs})
        while True:
            message = self.recv_json()
            if message.get("type") == "result" and message.get("id") == command_id:
                if not message.get("success"):
                    raise HAError(
                        f"WebSocket command {command_type} failed: {message.get('error')}"
                    )
                return message.get("result")

    def subscribe(self, event_type: str) -> int:
        command_id = self._next_id
        self._next_id += 1
        self.send_json(
            {"id": command_id, "type": "subscribe_events", "event_type": event_type}
        )
        while True:
            message = self.recv_json()
            if message.get("type") == "result" and message.get("id") == command_id:
                if not message.get("success"):
                    raise HAError(
                        f"subscribe_events({event_type}) failed: {message.get('error')}"
                    )
                return command_id

    def ping(self) -> None:
        self._send_frame(0x9, b"kinweave")

    def close(self) -> None:
        if self.sock is not None:
            try:
                self._send_frame(0x8, b"")
            except Exception:
                pass
            try:
                self.sock.close()
            finally:
                self.sock = None


def _safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


class HAHomeClient:
    """Typed-ish REST/WebSocket wrapper around Home Assistant Core."""

    def __init__(
        self,
        api_base: str,
        ws_url: str,
        token: str,
        *,
        rest_timeout: float = 15.0,
        ws_timeout: float = 12.0,
    ):
        self.api_base = api_base.rstrip("/")
        self.ws_url = ws_url
        self.token = token
        self.rest_timeout = rest_timeout
        self.ws_timeout = ws_timeout

    # ---- REST -----------------------------------------------------------------

    def _request_json(
        self, method: str, path: str, payload: Any = None, timeout: float | None = None
    ) -> Any:
        url = self.api_base + (path if path.startswith("/") else "/" + path)
        body = None
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json",
            "User-Agent": "kinweave-ha-bridge/0.1",
        }
        if payload is not None:
            body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(
                request, timeout=timeout if timeout is not None else self.rest_timeout
            ) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            try:
                error_body = exc.read().decode("utf-8", "replace")
            except Exception:
                error_body = ""
            raise HAHTTPError(exc.code, error_body[:1000]) from exc
        except (urllib.error.URLError, OSError) as exc:
            raise HAConnectionError(f"Home Assistant API request failed: {exc}") from exc
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise HAError("Home Assistant API returned invalid JSON") from exc

    def get_config(self) -> dict[str, Any]:
        value = self._request_json("GET", "/config")
        return value if isinstance(value, dict) else {}

    def get_states(self) -> list[dict[str, Any]]:
        value = self._request_json("GET", "/states")
        return [row for row in _safe_list(value) if isinstance(row, dict)]

    def get_state(self, entity_id: str) -> dict[str, Any]:
        value = self._request_json("GET", "/states/" + quote(entity_id, safe=""))
        return value if isinstance(value, dict) else {}

    def get_services(self) -> list[dict[str, Any]]:
        value = self._request_json("GET", "/services", timeout=30.0)
        return [row for row in _safe_list(value) if isinstance(row, dict)]

    def call_service(
        self,
        domain: str,
        service: str,
        data: dict[str, Any] | None = None,
        *,
        return_response: bool = False,
    ) -> Any:
        path = (
            "/services/"
            + quote(domain, safe="")
            + "/"
            + quote(service, safe="")
        )
        if return_response:
            path += "?return_response"
        return self._request_json("POST", path, payload=data if data is not None else {})

    def get_history(self, entity_id: str, hours: int) -> Any:
        start = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        path = (
            "/history/period/"
            + quote(start, safe="")
            + "?filter_entity_id="
            + quote(entity_id, safe="")
            + "&minimal_response&no_attributes"
        )
        return self._request_json("GET", path, timeout=30.0)

    # ---- WebSocket registries -------------------------------------------------

    def fetch_registries(self) -> dict[str, list[dict[str, Any]]]:
        """Fetch the registry data used to group devices/areas.

        The floor registry is optional (older Home Assistant versions may not
        support it); all other commands are required.
        """
        with HAWebSocket(self.ws_url, self.token, timeout=self.ws_timeout) as ws:
            registries: dict[str, list[dict[str, Any]]] = {
                "areas": _safe_list(ws.command("config/area_registry/list")),
                "devices": _safe_list(ws.command("config/device_registry/list")),
                "entities": _safe_list(ws.command("config/entity_registry/list")),
                "floors": [],
            }
            try:
                registries["floors"] = _safe_list(ws.command("config/floor_registry/list"))
            except HAError:
                # Home Assistant versions before the floor registry existed.
                pass
        return {
            key: [row for row in value if isinstance(row, dict)]
            for key, value in registries.items()
        }
