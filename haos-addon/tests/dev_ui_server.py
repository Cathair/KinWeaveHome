#!/usr/bin/env python3
"""Run the add-on against the fake Supervisor for local UI development.

Usage:
    python tests/dev_ui_server.py

Then open http://127.0.0.1:18099/ in a browser.  This is a development helper
only; it is not imported by the add-on or by the unit tests.
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
ADDON_DIR = TESTS_DIR.parent / "kinweave_haos"
for _path in (TESTS_DIR, ADDON_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from fake_ha import SUPERVISOR_TOKEN, FakeHA  # noqa: E402

from app.config import Options  # noqa: E402
from app.events import StateEventMonitor  # noqa: E402
from app.ha_client import HAHomeClient  # noqa: E402
from app.home_model import HomeModel  # noqa: E402
from app.server import Application, create_servers  # noqa: E402


def main() -> int:
    fake = FakeHA()
    fake.start()
    options = Options(
        title="KinWeave Home",
        allow_control=True,
        allowed_domains=frozenset(),
        refresh_seconds=30,
        event_buffer_size=200,
        state_cache_seconds=0.0,
        options_file="",
        data_dir="",
        api_port=18098,
        ingress_port=18099,
        bind_addr="127.0.0.1",
        api_base=fake.api_base,
        ws_url=fake.ws_url,
        api_token="dev-api-token",
        token_source="options",
    )
    client = HAHomeClient(options.api_base, options.ws_url, SUPERVISOR_TOKEN)
    model = HomeModel(client, options)
    monitor = StateEventMonitor(
        options.ws_url,
        SUPERVISOR_TOKEN,
        capacity=options.event_buffer_size,
        allowed_domains=options.allowed_domains,
    )
    app = Application(options, model, monitor)
    api_server, ui_server = create_servers(
        app, options.bind_addr, options.api_port, options.ingress_port
    )
    monitor.start()
    threading.Thread(target=api_server.serve_forever, daemon=True).start()
    threading.Thread(target=ui_server.serve_forever, daemon=True).start()
    print(f"UI:  http://127.0.0.1:{options.ingress_port}/", flush=True)
    print(
        f"API: http://127.0.0.1:{options.api_port}/api/v1/model "
        f"(Bearer {options.api_token})",
        flush=True,
    )
    print("Press Ctrl-C to stop.", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        monitor.stop()
        api_server.shutdown()
        ui_server.shutdown()
        api_server.server_close()
        ui_server.server_close()
        fake.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
