from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
ADDON_DIR = TESTS_DIR.parent / "kinweave_haos"
for _path in (TESTS_DIR, ADDON_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from fake_ha import FakeHA, SUPERVISOR_TOKEN  # noqa: E402

from app.config import Options, _parse_domains, load_options  # noqa: E402
from app.events import StateEventMonitor  # noqa: E402
from app.ha_client import HAHomeClient  # noqa: E402
from app.home_model import HomeModel  # noqa: E402
from app.server import Application, create_servers  # noqa: E402


def make_options(**overrides) -> Options:
    defaults = dict(
        title="Test Home",
        allow_control=True,
        allowed_domains=frozenset(),
        refresh_seconds=30,
        event_buffer_size=50,
        state_cache_seconds=0.0,
        options_file="",
        data_dir="",
        api_port=8098,
        ingress_port=8099,
        bind_addr="127.0.0.1",
        api_base="",
        ws_url="",
        api_token="test-api-token",
        token_source="options",
    )
    defaults.update(overrides)
    return Options(**defaults)


def free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


def request(url: str, method: str = "GET", token: str | None = None, body=None):
    data = None
    headers = {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            raw = response.read()
            status = response.status
            content_type = response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status = exc.code
        content_type = exc.headers.get("Content-Type", "")
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        parsed = None
    return status, parsed, raw, content_type


class RunningServers:
    def __init__(self, app: Application):
        self.api_port = free_port()
        self.ingress_port = free_port()
        self.api_server, self.ui_server = create_servers(
            app, "127.0.0.1", self.api_port, self.ingress_port
        )
        self.threads = [
            threading.Thread(target=self.api_server.serve_forever, daemon=True),
            threading.Thread(target=self.ui_server.serve_forever, daemon=True),
        ]
        for thread in self.threads:
            thread.start()

    def stop(self) -> None:
        for server in (self.api_server, self.ui_server):
            server.shutdown()
            server.server_close()
        for thread in self.threads:
            thread.join(timeout=2)


class BridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fake = FakeHA()
        cls.fake.start()
        cls.options = make_options(
            api_base=cls.fake.api_base, ws_url=cls.fake.ws_url
        )
        cls.client = HAHomeClient(
            cls.fake.api_base, cls.fake.ws_url, SUPERVISOR_TOKEN
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.fake.stop()

    def test_websocket_registry_fetch(self) -> None:
        registries = self.client.fetch_registries()
        self.assertEqual(len(registries["areas"]), 3)
        self.assertEqual(len(registries["floors"]), 1)
        self.assertEqual(len(registries["devices"]), 4)
        self.assertEqual(len(registries["entities"]), 11)

    def test_model_auto_adapts_without_per_device_rules(self) -> None:
        model = HomeModel(self.client, self.options)
        snapshot = model.snapshot(force=True)
        entities = {row["entity_id"]: row for row in snapshot["entities"]}

        self.assertEqual(snapshot["counts"]["areas"], 3)
        self.assertEqual(snapshot["counts"]["floors"], 1)
        self.assertEqual(snapshot["counts"]["devices"], 4)
        self.assertEqual(snapshot["counts"]["entities"], 11)
        self.assertEqual(snapshot["counts"]["states"], 10)
        self.assertNotIn("registry_unavailable", snapshot["warnings"])

        light = entities["light.living_room"]
        self.assertEqual(light["area_id"], "living_room")
        self.assertEqual(light["area_name"], "客厅")
        self.assertEqual(light["device_name"], "客厅主灯")
        self.assertIn("set_brightness", light["capabilities"])
        self.assertEqual(light["attributes"]["brightness"], 128)

        future = entities["my_new_thing.future_device"]
        self.assertEqual(future["domain"], "my_new_thing")
        self.assertEqual(future["capabilities"], [])
        self.assertEqual(future["device_name"], "Future device")

        self.assertTrue(entities["sensor.hidden_temp"]["hidden"])
        self.assertFalse(entities["sensor.hidden_temp"]["disabled"])
        self.assertFalse(entities["sensor.disabled_temp"]["state_exists"])
        self.assertTrue(entities["sensor.disabled_temp"]["disabled"])

        # Area inheritance: entity registry has no area, device supplies it.
        self.assertEqual(entities["cover.living_room"]["area_name"], "客厅")
        # An entity in the registry with no state is still represented.
        self.assertIn("sensor.disabled_temp", entities)

    def test_allowed_domains_filter_model_and_services(self) -> None:
        options = make_options(
            api_base=self.fake.api_base,
            ws_url=self.fake.ws_url,
            allowed_domains=frozenset({"light", "sensor"}),
        )
        model = HomeModel(self.client, options)
        snapshot = model.snapshot(force=True)
        domains = {row["domain"] for row in snapshot["entities"]}
        self.assertEqual(domains, {"light", "sensor"})
        self.assertEqual(len(snapshot["entities"]), 4)
        service_domains = [entry["domain"] for entry in model.services(force=True)]
        self.assertEqual(service_domains, ["light"])

    def test_rest_service_call_and_history(self) -> None:
        before = len(self.fake.service_calls)
        result = self.client.call_service(
            "light", "turn_on", {"entity_id": "light.living_room", "brightness_pct": 50}
        )
        self.assertEqual(result, [])
        self.assertEqual(len(self.fake.service_calls), before + 1)
        call = self.fake.service_calls[-1]
        self.assertEqual(call["domain"], "light")
        self.assertEqual(call["service"], "turn_on")
        self.assertEqual(call["data"]["brightness_pct"], 50)

        response = self.client.call_service(
            "scene", "turn_on", {"entity_id": "scene.movie"}, return_response=True
        )
        self.assertIn("service_response", response)

        history = self.client.get_history("sensor.outdoor_temperature", 24)
        self.assertEqual(history[0][1]["state"], "23.5")

    def test_event_monitor_and_domain_filter(self) -> None:
        monitor = StateEventMonitor(
            self.fake.ws_url,
            SUPERVISOR_TOKEN,
            capacity=50,
            allowed_domains=frozenset({"light"}),
        )
        monitor.start()
        try:
            deadline = time.time() + 5
            while time.time() < deadline:
                status = monitor.status()
                if status["connected"] and status["subscribed"]:
                    break
                time.sleep(0.05)
            status = monitor.status()
            self.assertTrue(status["connected"], status)
            self.assertTrue(status["subscribed"], status)

            # Wait until the subscription is registered on the fake server.
            deadline = time.time() + 3
            while time.time() < deadline and not self.fake.ws.connections:
                time.sleep(0.05)
            self.fake.ws.push_state_changed(
                "light.living_room", "off", "on", {"friendly_name": "客厅主灯"}
            )
            self.fake.ws.push_state_changed(
                "switch.kitchen_plug", "off", "on", {"friendly_name": "厨房插座"}
            )
            deadline = time.time() + 3
            while time.time() < deadline:
                status = monitor.status()
                if status["recorded"] >= 1 and status["received"] >= 2:
                    break
                time.sleep(0.05)

            result = monitor.query()
            self.assertEqual(result["events"][0]["entity_id"], "light.living_room")
            self.assertEqual(len(result["events"]), 1)
            self.assertEqual(result["monitor"]["received"], 2)
            self.assertEqual(result["monitor"]["recorded"], 1)
            self.assertEqual(result["monitor"]["filter_domains"], ["light"])
        finally:
            monitor.stop()

    def test_http_api_ui_and_auth(self) -> None:
        model = HomeModel(self.client, self.options)
        app = Application(self.options, model, monitor=None)
        servers = RunningServers(app)
        try:
            api = f"http://127.0.0.1:{servers.api_port}"
            ui = f"http://127.0.0.1:{servers.ingress_port}"

            status, _, _, _ = request(f"{api}/health")
            self.assertEqual(status, 200)

            status, _, _, _ = request(f"{api}/api/v1/model")
            self.assertEqual(status, 401)
            status, _, _, _ = request(f"{api}/api/v1/model", token="wrong")
            self.assertEqual(status, 401)

            status, payload, _, _ = request(f"{api}/api/v1/model", token="test-api-token")
            self.assertEqual(status, 200)
            self.assertEqual(payload["status"], "ok")
            self.assertEqual(payload["counts"]["entities"], 11)
            self.assertIn("light.living_room", {e["entity_id"] for e in payload["entities"]})

            status, payload, _, _ = request(
                f"{api}/api/v1/entities?domain=light", token="test-api-token"
            )
            self.assertEqual(status, 200)
            self.assertEqual(payload["total"], 1)
            self.assertIn("set_brightness", payload["entities"][0]["capabilities"])

            status, payload, _, _ = request(
                f"{api}/api/v1/services", token="test-api-token"
            )
            self.assertEqual(status, 200)
            self.assertIn("light", [entry["domain"] for entry in payload["services"]])

            status, payload, _, _ = request(
                f"{api}/api/v1/services/light/turn_on",
                method="POST",
                token="test-api-token",
                body={"entity_id": "light.living_room", "brightness_pct": 30},
            )
            self.assertEqual(status, 200)
            self.assertEqual(payload["status"], "ok")
            self.assertEqual(self.fake.service_calls[-1]["data"]["brightness_pct"], 30)

            status, payload, _, _ = request(
                f"{api}/api/v1/entities/sensor.outdoor_temperature/history?hours=2",
                token="test-api-token",
            )
            self.assertEqual(status, 200)
            self.assertEqual(payload["history"][0][1]["state"], "23.5")

            status, payload, _, _ = request(
                f"{api}/api/v1/events", token="test-api-token"
            )
            self.assertEqual(status, 200)
            self.assertEqual(payload["events"], [])

            # Machine API must not expose UI/settings routes.
            status, _, _, _ = request(
                f"{api}/ui-api/v1/settings", token="test-api-token"
            )
            self.assertEqual(status, 404)

            status, _, raw, content_type = request(f"{ui}/")
            self.assertEqual(status, 200)
            self.assertIn("text/html", content_type)
            self.assertIn(b"KinWeave", raw)
            self.assertIn(b"home-core.js", raw)

            status, _, raw, content_type = request(f"{ui}/mobile")
            self.assertEqual(status, 200)
            self.assertIn("text/html", content_type)
            self.assertIn(b"roomSheet", raw)
            self.assertIn(b"quickScenes", raw)

            status, _, raw, content_type = request(f"{ui}/advanced")
            self.assertEqual(status, 200)
            self.assertIn("text/html", content_type)
            self.assertIn("全部实体".encode("utf-8"), raw)

            status, _, raw, content_type = request(f"{ui}/home-core.js")
            self.assertEqual(status, 200)
            self.assertIn("javascript", content_type)
            self.assertIn(b"window.KWHome", raw)

            status, _, raw, content_type = request(f"{ui}/home-cards.css")
            self.assertEqual(status, 200)
            self.assertIn("text/css", content_type)
            self.assertIn(b".sensor-tile", raw)

            status, _, raw, content_type = request(f"{ui}/floorplan.svg")
            self.assertEqual(status, 200)
            self.assertIn("image/svg+xml", content_type)
            self.assertIn(b"<svg", raw)

            status, payload, _, _ = request(f"{ui}/ui-api/v1/settings")
            self.assertEqual(status, 200)
            self.assertEqual(payload["api_token"], "test-api-token")

            status, payload, _, _ = request(f"{ui}/ui-api/v1/model")
            self.assertEqual(status, 200)
            self.assertEqual(payload["counts"]["entities"], 11)

            # Ingress listener does not expose the token-protected API namespace.
            status, _, _, _ = request(f"{ui}/api/v1/model")
            self.assertEqual(status, 404)

            # POST through the UI proxy also works (same-origin, HA-authenticated).
            status, payload, _, _ = request(
                f"{ui}/ui-api/v1/services/light/turn_off",
                method="POST",
                body={"entity_id": "light.living_room"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(self.fake.service_calls[-1]["service"], "turn_off")
        finally:
            servers.stop()

    def test_allowed_domains_wildcard(self) -> None:
        self.assertEqual(_parse_domains("*"), frozenset())
        self.assertEqual(_parse_domains("light, all"), frozenset())
        self.assertEqual(
            _parse_domains(" Light, sensor ,switch "),
            frozenset({"light", "sensor", "switch"}),
        )

    def test_read_only_mode_blocks_calls(self) -> None:
        options = make_options(
            api_base=self.fake.api_base,
            ws_url=self.fake.ws_url,
            allow_control=False,
        )
        model = HomeModel(self.client, options)
        app = Application(options, model, monitor=None)
        response = app.api(
            "POST",
            "/api/v1/services/light/turn_on",
            {},
            b'{"entity_id":"light.living_room"}',
        )
        self.assertEqual(response.status, 403)
        info = app.info()
        self.assertFalse(info["control_enabled"])

    def test_config_token_is_persisted_under_data_dir(self) -> None:
        workdir = TESTS_DIR / "_config_test_data"
        workdir.mkdir(exist_ok=True)
        options_path = workdir / "options.json"
        options_path.write_text(
            json.dumps(
                {
                    "title": "My Home",
                    "allow_control": False,
                    "allowed_domains": "light, switch",
                    "refresh_seconds": 12,
                    "event_buffer_size": 77,
                }
            ),
            encoding="utf-8",
        )
        old = {
            key: os.environ.get(key)
            for key in (
                "KINWEAVE_OPTIONS_FILE",
                "KINWEAVE_DATA_DIR",
                "KINWEAVE_API_TOKEN",
            )
        }
        try:
            os.environ["KINWEAVE_OPTIONS_FILE"] = str(options_path)
            os.environ["KINWEAVE_DATA_DIR"] = str(workdir)
            os.environ.pop("KINWEAVE_API_TOKEN", None)
            first = load_options()
            self.assertFalse(first.allow_control)
            self.assertEqual(first.allowed_domains, frozenset({"light", "switch"}))
            self.assertEqual(first.refresh_seconds, 12)
            self.assertEqual(first.event_buffer_size, 77)
            self.assertEqual(first.token_source, "generated")
            self.assertTrue((workdir / "api_token").exists())
            second = load_options()
            self.assertEqual(first.api_token, second.api_token)

            os.environ["KINWEAVE_API_TOKEN"] = "env-token"
            third = load_options()
            self.assertEqual(third.api_token, "env-token")
            self.assertEqual(third.token_source, "environment")
        finally:
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            for name in ("options.json", "api_token"):
                path = workdir / name
                if path.exists():
                    path.unlink()
            try:
                workdir.rmdir()
            except OSError:
                pass


if __name__ == "__main__":
    unittest.main()
