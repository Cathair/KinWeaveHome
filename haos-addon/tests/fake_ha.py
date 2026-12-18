"""Tiny fake Home Assistant Supervisor (REST + WebSocket) for tests."""

from __future__ import annotations

import base64
import hashlib
import json
import socket
import socketserver
import struct
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

SUPERVISOR_TOKEN = "test-supervisor-token"
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def default_fixture() -> dict[str, Any]:
    return {
        "config": {
            "version": "2026.12.0",
            "location_name": "Test Home",
            "time_zone": "Asia/Shanghai",
            "unit_system": {"temperature": "°C"},
            "language": "zh-Hans",
        },
        "areas": [
            {"area_id": "living_room", "name": "客厅", "floor_id": "first", "aliases": []},
            {"area_id": "kitchen", "name": "厨房", "floor_id": "first", "aliases": []},
            {"area_id": "bedroom", "name": "卧室", "floor_id": "first", "aliases": []},
        ],
        "floors": [{"floor_id": "first", "name": "一楼", "level": 1}],
        "devices": [
            {
                "id": "dev_light",
                "name": "客厅主灯",
                "manufacturer": "Acme",
                "model": "L1",
                "area_id": "living_room",
                "config_entry_id": "entry_light",
            },
            {
                "id": "dev_switch",
                "name": "厨房插座",
                "manufacturer": "Acme",
                "model": "S1",
                "area_id": "kitchen",
            },
            {
                "id": "dev_climate",
                "name": "卧室空调",
                "manufacturer": "Thermo",
                "model": "C1",
                "area_id": "bedroom",
            },
        ],
        "entities": [
            {
                "entity_id": "light.living_room",
                "platform": "demo",
                "device_id": "dev_light",
                "area_id": None,
                "name": None,
                "original_name": "Living Room Light",
            },
            {
                "entity_id": "switch.kitchen_plug",
                "platform": "demo",
                "device_id": "dev_switch",
                "area_id": "kitchen",
                "name": None,
                "original_name": "Kitchen Plug",
            },
            {
                "entity_id": "climate.bedroom",
                "platform": "demo",
                "device_id": "dev_climate",
                "area_id": "bedroom",
                "name": "Bedroom AC",
                "original_name": "AC",
            },
            {
                "entity_id": "sensor.outdoor_temperature",
                "platform": "demo",
                "device_id": None,
                "area_id": "living_room",
                "name": "Outdoor temperature",
                "original_name": "Outdoor temperature",
            },
            {
                "entity_id": "binary_sensor.front_door",
                "platform": "demo",
                "device_id": None,
                "area_id": "living_room",
                "name": "Front door",
                "original_name": "Front door",
            },
            {
                "entity_id": "cover.living_room",
                "platform": "demo",
                "device_id": "dev_light",
                "area_id": None,
                "name": "Living Room Shade",
                "original_name": "Shade",
            },
            {
                "entity_id": "lock.front_door",
                "platform": "demo",
                "device_id": None,
                "area_id": "living_room",
                "name": "Front lock",
                "original_name": "Front lock",
            },
            {
                "entity_id": "media_player.tv",
                "platform": "demo",
                "device_id": None,
                "area_id": "living_room",
                "name": "Living Room TV",
                "original_name": "TV",
            },
            {
                "entity_id": "sensor.hidden_temp",
                "platform": "demo",
                "device_id": None,
                "area_id": "bedroom",
                "name": "Hidden temp",
                "original_name": "Hidden temp",
                "hidden_by": "user",
            },
            {
                "entity_id": "sensor.disabled_temp",
                "platform": "demo",
                "device_id": None,
                "area_id": "bedroom",
                "name": "Disabled temp",
                "original_name": "Disabled temp",
                "disabled_by": "user",
            },
            {
                "entity_id": "my_new_thing.future_device",
                "platform": "future",
                "device_id": "dev_future",
                "area_id": None,
                "name": "Future device",
                "original_name": "Future device",
            },
        ],
        "extra_devices": [
            {
                "id": "dev_future",
                "name": "Future device",
                "manufacturer": "FutureCorp",
                "model": "X",
                "area_id": "kitchen",
            }
        ],
        "states": [
            {
                "entity_id": "light.living_room",
                "state": "on",
                "attributes": {
                    "friendly_name": "客厅主灯",
                    "brightness": 128,
                    "supported_color_modes": ["color_temp", "hs"],
                    "supported_features": 0,
                },
                "last_changed": "2026-12-18T10:00:00+00:00",
                "last_updated": "2026-12-18T10:00:00+00:00",
            },
            {
                "entity_id": "switch.kitchen_plug",
                "state": "on",
                "attributes": {"friendly_name": "厨房插座"},
            },
            {
                "entity_id": "climate.bedroom",
                "state": "heat",
                "attributes": {
                    "friendly_name": "Bedroom AC",
                    "temperature": 24,
                    "current_temperature": 22,
                    "temperature_unit": "°C",
                    "hvac_modes": ["off", "heat", "cool"],
                    "fan_modes": ["auto", "low"],
                    "fan_mode": "auto",
                    "supported_features": 9,
                },
            },
            {
                "entity_id": "sensor.outdoor_temperature",
                "state": "23.5",
                "attributes": {
                    "friendly_name": "Outdoor temperature",
                    "unit_of_measurement": "°C",
                    "device_class": "temperature",
                    "state_class": "measurement",
                },
            },
            {
                "entity_id": "binary_sensor.front_door",
                "state": "off",
                "attributes": {"friendly_name": "Front door", "device_class": "door"},
            },
            {
                "entity_id": "cover.living_room",
                "state": "closed",
                "attributes": {
                    "friendly_name": "Living Room Shade",
                    "current_position": 0,
                    "supported_features": 4,
                },
            },
            {
                "entity_id": "lock.front_door",
                "state": "locked",
                "attributes": {"friendly_name": "Front lock", "supported_features": 0},
            },
            {
                "entity_id": "media_player.tv",
                "state": "playing",
                "attributes": {
                    "friendly_name": "Living Room TV",
                    "volume_level": 0.3,
                    "source_list": ["HDMI1", "TV"],
                    "source": "HDMI1",
                    "supported_features": 1 | 4 | 8 | 2048 | 16384,
                },
            },
            {
                "entity_id": "sensor.hidden_temp",
                "state": "21",
                "attributes": {"friendly_name": "Hidden temp", "unit_of_measurement": "°C"},
            },
            {
                "entity_id": "my_new_thing.future_device",
                "state": "on",
                "attributes": {"friendly_name": "Future device"},
            },
        ],
        "services": [
            {
                "domain": "light",
                "services": {
                    "turn_on": {"name": "Turn on", "fields": {}},
                    "turn_off": {"name": "Turn off", "fields": {}},
                    "toggle": {"name": "Toggle", "fields": {}},
                },
            },
            {
                "domain": "switch",
                "services": {"turn_on": {"name": "Turn on"}, "turn_off": {"name": "Turn off"}},
            },
            {
                "domain": "climate",
                "services": {
                    "set_temperature": {"name": "Set temperature", "fields": {}},
                    "set_hvac_mode": {"name": "Set HVAC mode", "fields": {}},
                },
            },
            {
                "domain": "scene",
                "services": {"turn_on": {"name": "Turn on"}},
            },
            {
                "domain": "media_player",
                "services": {
                    "media_play_pause": {"name": "Play/pause"},
                    "volume_set": {"name": "Volume set", "fields": {}},
                },
            },
            {
                "domain": "vacuum",
                "services": {
                    "start": {"name": "Start"},
                    "return_to_base": {"name": "Return to base"},
                },
            },
        ],
        "history": [
            [
                {
                    "entity_id": "sensor.outdoor_temperature",
                    "state": "22.0",
                    "last_changed": "2026-12-17T10:00:00+00:00",
                },
                {
                    "entity_id": "sensor.outdoor_temperature",
                    "state": "23.5",
                    "last_changed": "2026-12-18T10:00:00+00:00",
                },
            ]
        ],
    }


def _read_exact(sock: socket.socket, count: int) -> bytes:
    chunks = []
    total = 0
    while total < count:
        chunk = sock.recv(count - total)
        if not chunk:
            raise ConnectionError("socket closed")
        chunks.append(chunk)
        total += len(chunk)
    return b"".join(chunks)


def _read_ws_frame(sock: socket.socket) -> tuple[int, bytes]:
    b1, b2 = _read_exact(sock, 2)
    opcode = b1 & 0x0F
    masked = bool(b2 & 0x80)
    length = b2 & 0x7F
    if length == 126:
        length = struct.unpack("!H", _read_exact(sock, 2))[0]
    elif length == 127:
        length = struct.unpack("!Q", _read_exact(sock, 8))[0]
    mask = _read_exact(sock, 4) if masked else b""
    payload = _read_exact(sock, length)
    if masked:
        payload = bytes(byte ^ mask[i % 4] for i, byte in enumerate(payload))
    return opcode, payload


def _send_ws_frame(sock: socket.socket, opcode: int, payload: bytes) -> None:
    header = bytes([0x80 | opcode])
    size = len(payload)
    if size < 126:
        header += bytes([size])
    elif size <= 0xFFFF:
        header += bytes([126]) + struct.pack("!H", size)
    else:
        header += bytes([127]) + struct.pack("!Q", size)
    sock.sendall(header + payload)


class _Connection:
    def __init__(self, sock: socket.socket):
        self.sock = sock
        self.lock = threading.Lock()
        self.subscription_id: int | None = None

    def send_json(self, obj: Any) -> None:
        payload = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        with self.lock:
            _send_ws_frame(self.sock, 0x1, payload)


class FakeWebSocketServer:
    def __init__(self, fake: "FakeHA"):
        self.fake = fake
        self.httpd: socketserver.ThreadingTCPServer | None = None
        self.thread: threading.Thread | None = None
        self.connections: list[_Connection] = []
        self.lock = threading.Lock()

    def start(self) -> None:
        ws_server = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self) -> None:
                ws_server.handle_connection(self.request)

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        self.httpd = Server(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, name="fake-ha-ws", daemon=True
        )
        self.thread.start()

    @property
    def port(self) -> int:
        assert self.httpd is not None
        return int(self.httpd.server_address[1])

    def stop(self) -> None:
        if self.httpd is not None:
            self.httpd.shutdown()
            self.httpd.server_close()

    def handle_connection(self, sock: socket.socket) -> None:
        data = b""
        try:
            while b"\r\n\r\n" not in data:
                chunk = sock.recv(4096)
                if not chunk:
                    return
                data += chunk
            header, _ = data.split(b"\r\n\r\n", 1)
            lines = header.decode("latin1").split("\r\n")
            headers = {}
            for line in lines[1:]:
                if ":" in line:
                    name, value = line.split(":", 1)
                    headers[name.strip().lower()] = value.strip()
            key = headers.get("sec-websocket-key", "")
            accept = base64.b64encode(
                hashlib.sha1((key + WS_GUID).encode("ascii")).digest()
            ).decode("ascii")
            response = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
            ).encode("ascii")
            sock.sendall(response)
            connection = _Connection(sock)
            with self.lock:
                self.connections.append(connection)
            connection.send_json({"type": "auth_required", "ha_version": "2026.12.0"})
            authed = False
            while True:
                opcode, payload = _read_ws_frame(sock)
                if opcode == 0x8:
                    break
                if opcode == 0x9:
                    with connection.lock:
                        _send_ws_frame(sock, 0xA, payload)
                    continue
                if opcode != 0x1:
                    continue
                message = json.loads(payload.decode("utf-8"))
                if not authed:
                    if message.get("type") != "auth":
                        connection.send_json(
                            {"type": "auth_invalid", "message": "auth expected"}
                        )
                        break
                    if message.get("access_token") != self.fake.token:
                        connection.send_json(
                            {"type": "auth_invalid", "message": "bad token"}
                        )
                        break
                    authed = True
                    connection.send_json({"type": "auth_ok", "ha_version": "2026.12.0"})
                    continue

                msg_type = message.get("type")
                command_id = message.get("id")
                if msg_type == "config/area_registry/list":
                    connection.send_json(
                        {
                            "id": command_id,
                            "type": "result",
                            "success": True,
                            "result": self.fake.registries["areas"],
                        }
                    )
                elif msg_type == "config/device_registry/list":
                    connection.send_json(
                        {
                            "id": command_id,
                            "type": "result",
                            "success": True,
                            "result": self.fake.registries["devices"],
                        }
                    )
                elif msg_type == "config/entity_registry/list":
                    connection.send_json(
                        {
                            "id": command_id,
                            "type": "result",
                            "success": True,
                            "result": self.fake.registries["entities"],
                        }
                    )
                elif msg_type == "config/floor_registry/list":
                    connection.send_json(
                        {
                            "id": command_id,
                            "type": "result",
                            "success": True,
                            "result": self.fake.registries.get("floors", []),
                        }
                    )
                elif msg_type == "subscribe_events":
                    connection.subscription_id = command_id
                    connection.send_json(
                        {"id": command_id, "type": "result", "success": True, "result": None}
                    )
                else:
                    connection.send_json(
                        {
                            "id": command_id,
                            "type": "result",
                            "success": False,
                            "error": {"code": "unknown_command", "message": msg_type},
                        }
                    )
        except (ConnectionError, OSError, ValueError):
            pass
        finally:
            with self.lock:
                self.connections = [c for c in self.connections if c.sock is not sock]
            try:
                sock.close()
            except OSError:
                pass

    def push_state_changed(
        self,
        entity_id: str,
        old_state: str | None,
        new_state: str | None,
        attributes: dict[str, Any] | None = None,
    ) -> int:
        with self.lock:
            targets = [c for c in self.connections if c.subscription_id is not None]
        payload = {
            "type": "event",
            "event": {
                "event_type": "state_changed",
                "time_fired": "2026-12-18T12:00:00.000Z",
                "data": {
                    "entity_id": entity_id,
                    "old_state": {"state": old_state, "attributes": attributes or {}},
                    "new_state": {"state": new_state, "attributes": attributes or {}},
                },
                "context": {"id": "ctx-test"},
            },
        }
        for connection in targets:
            message = dict(payload)
            message["id"] = connection.subscription_id
            connection.send_json(message)
        return len(targets)


class FakeHA:
    def __init__(self, token: str = SUPERVISOR_TOKEN):
        self.token = token
        fixture = default_fixture()
        self.config = fixture["config"]
        self.registries = {
            "areas": fixture["areas"],
            "floors": fixture["floors"],
            "devices": fixture["devices"] + fixture["extra_devices"],
            "entities": fixture["entities"],
        }
        self.states = fixture["states"]
        self.services = fixture["services"]
        self.history = fixture["history"]
        self.service_calls: list[dict[str, Any]] = []
        self.ws = FakeWebSocketServer(self)
        self._rest: ThreadingHTTPServer | None = None
        self._rest_thread: threading.Thread | None = None

    def start(self) -> None:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "FakeHA"

            def log_message(self, fmt: str, *args: Any) -> None:
                return

            def _send(self, status: int, obj: Any) -> None:
                body = json.dumps(obj, separators=(",", ":")).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _authorized(self) -> bool:
                return self.headers.get("Authorization") == f"Bearer {fake.token}"

            def do_GET(self) -> None:
                if not self._authorized():
                    self._send(401, {"message": "Unauthorized"})
                    return
                parsed = urlsplit(self.path)
                path = parsed.path
                if path == "/api/config":
                    self._send(200, fake.config)
                elif path == "/api/states":
                    self._send(200, fake.states)
                elif path.startswith("/api/states/"):
                    entity_id = unquote(path[len("/api/states/") :])
                    for row in fake.states:
                        if row.get("entity_id") == entity_id:
                            self._send(200, row)
                            return
                    self._send(404, {"message": "Entity not found"})
                elif path == "/api/services":
                    self._send(200, fake.services)
                elif path.startswith("/api/history/period/"):
                    self._send(200, fake.history)
                else:
                    self._send(404, {"message": "not found"})

            def do_POST(self) -> None:
                if not self._authorized():
                    self._send(401, {"message": "Unauthorized"})
                    return
                parsed = urlsplit(self.path)
                if not parsed.path.startswith("/api/services/"):
                    self._send(404, {"message": "not found"})
                    return
                parts = parsed.path[len("/api/services/") :].split("/")
                if len(parts) != 2:
                    self._send(404, {"message": "not found"})
                    return
                domain, service = unquote(parts[0]), unquote(parts[1])
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8"))
                except ValueError:
                    self._send(400, {"message": "bad json"})
                    return
                if not isinstance(data, dict):
                    self._send(400, {"message": "body must be an object"})
                    return
                fake.service_calls.append(
                    {"domain": domain, "service": service, "data": data}
                )
                if parse_qs(parsed.query, keep_blank_values=True).get("return_response") is not None:
                    self._send(
                        200,
                        {
                            "changed_states": [],
                            "service_response": {
                                "ok": True,
                                "domain": domain,
                                "service": service,
                            },
                        },
                    )
                else:
                    self._send(200, [])

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        self._rest = server
        self._rest_thread = threading.Thread(
            target=server.serve_forever, name="fake-ha-rest", daemon=True
        )
        self._rest_thread.start()
        self.ws.start()

    def stop(self) -> None:
        if self._rest is not None:
            self._rest.shutdown()
            self._rest.server_close()
        self.ws.stop()

    @property
    def api_base(self) -> str:
        assert self._rest is not None
        return f"http://127.0.0.1:{self._rest.server_address[1]}/api"

    @property
    def ws_url(self) -> str:
        return f"ws://127.0.0.1:{self.ws.port}/core/websocket"
