#!/usr/bin/env python3
"""Create the Home Assistant Template media_player used by the TV simulator.

Home Assistant has no MQTT media_player platform, so the simulator publishes a
normal MQTT TV backend and this helper maps it to a media_player entity:

    switch.kw_sim_tv_power      -> media_player.kw_sim_tv state
    switch.kw_sim_tv_playback   -> play / pause
    switch.kw_sim_tv_mute       -> mute
    number.kw_sim_tv_volume     -> volume
    select.kw_sim_tv_source     -> source / source_list

Run this after kinweave_device_simulator.py has published its discovery
messages.  The helper uses only Home Assistant's built-in Template helper; it
does not import or patch KinWeave.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional


def request(
    base_url: str,
    token: str,
    method: str,
    path: str,
    payload: Any = None,
    *,
    accept_404: bool = False,
):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        base_url.rstrip("/") + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            raw = response.read().decode("utf-8")
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        if accept_404 and exc.code == 404:
            return 404, None
        raw = exc.read().decode("utf-8", "replace")
        raise SystemExit(f"HA API {method} {path} failed: HTTP {exc.code}: {raw}")


def state_exists(base_url: str, token: str, entity_id: str) -> bool:
    status, _ = request(
        base_url,
        token,
        "GET",
        f"/api/states/{entity_id}",
        accept_404=True,
    )
    return status == 200


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ha-url",
        default=os.environ.get("HA_URL"),
        help="Home Assistant base URL, e.g. http://homeassistant.local (or HA_URL env).",
    )
    parser.add_argument(
        "--token-file",
        default=os.environ.get("HA_TOKEN_FILE"),
        help="File containing a Home Assistant long-lived access token.",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("HA_TOKEN"),
        help="Home Assistant long-lived access token (prefer --token-file).",
    )
    parser.add_argument(
        "--device-id",
        default=None,
        help="Optional HA device_id to attach the Template helper to.",
    )
    parser.add_argument(
        "--name",
        default="客厅 电视",
        help="Friendly name for the Template media_player helper (default: 客厅 电视).",
    )
    args = parser.parse_args(argv)

    if not args.ha_url:
        raise SystemExit("--ha-url (or HA_URL) is required")
    token = args.token
    if not token and args.token_file:
        token = Path(args.token_file).read_text(encoding="utf-8").strip()
    if not token:
        raise SystemExit("provide --token-file/--token or set HA_TOKEN")

    target = "media_player.kw_sim_tv"
    if state_exists(args.ha_url, token, target):
        print(f"{target} already exists; nothing created.")
        return 0
    for backend in (
        "switch.kw_sim_tv_power",
        "switch.kw_sim_tv_playback",
        "switch.kw_sim_tv_mute",
        "number.kw_sim_tv_volume",
        "select.kw_sim_tv_source",
    ):
        if not state_exists(args.ha_url, token, backend):
            raise SystemExit(
                f"backend entity {backend} not found; start "
                "kinweave_device_simulator.py first and wait for MQTT discovery"
            )

    _, flow = request(
        args.ha_url,
        token,
        "POST",
        "/api/config/config_entries/flow",
        {"handler": "template"},
    )
    if flow.get("type") != "menu":
        raise SystemExit(f"unexpected template flow result: {flow}")
    flow_id = flow["flow_id"]
    _, result = request(
        args.ha_url,
        token,
        "POST",
        f"/api/config/config_entries/flow/{flow_id}",
        {"next_step_id": "media_player"},
    )
    if result.get("type") != "form":
        raise SystemExit(f"unexpected template media_player flow result: {result}")

    power = "switch.kw_sim_tv_power"
    playback = "switch.kw_sim_tv_playback"
    mute = "switch.kw_sim_tv_mute"
    volume = "number.kw_sim_tv_volume"
    source = "select.kw_sim_tv_source"

    form = {
        "name": args.name,
        "state": (
            "{% if not is_state('switch.kw_sim_tv_power','on') %}off"
            "{% elif is_state('switch.kw_sim_tv_playback','on') %}playing"
            "{% else %}paused{% endif %}"
        ),
        "turn_on": [{"action": "switch.turn_on", "target": {"entity_id": power}}],
        "turn_off": [{"action": "switch.turn_off", "target": {"entity_id": power}}],
        "volume_level": "{{ (states('number.kw_sim_tv_volume') | float(0)) / 100 }}",
        "is_volume_muted": "{{ is_state('switch.kw_sim_tv_mute','on') }}",
        "volume_set": [
            {
                "action": "number.set_value",
                "target": {"entity_id": volume},
                "data": {"value": "{{ (volume_level * 100) | round(0) | int }}"},
            }
        ],
        "volume_mute": [{"action": "switch.toggle", "target": {"entity_id": mute}}],
        "media_play": [{"action": "switch.turn_on", "target": {"entity_id": playback}}],
        "media_pause": [{"action": "switch.turn_off", "target": {"entity_id": playback}}],
        "source": "{{ states('select.kw_sim_tv_source') }}",
        "source_list": "{{ state_attr('select.kw_sim_tv_source','options') }}",
        "select_source": [
            {
                "action": "select.select_option",
                "target": {"entity_id": source},
                "data": {"option": "{{ source }}"},
            }
        ],
        "device_class": "tv",
    }
    if args.device_id:
        form["device_id"] = args.device_id

    _, result = request(
        args.ha_url,
        token,
        "POST",
        f"/api/config/config_entries/flow/{flow_id}",
        form,
    )
    if result.get("type") != "create_entry":
        raise SystemExit(f"Template helper creation failed: {result}")
    entry_id = (result.get("result") or {}).get("entry_id")
    print(f"Created {target} (Template config entry {entry_id}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
