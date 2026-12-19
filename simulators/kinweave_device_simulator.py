#!/usr/bin/env python3
"""KinWeave Home Assistant test-device simulator.

This program uses *standard Home Assistant MQTT discovery* to create a
representative family of test devices.  It intentionally does not depend on,
import, or patch any KinWeave code.  The point is to observe how the current
KinWeave adapter/UI behaves with real HA entity shapes.

The TV media_player is special: Home Assistant has no MQTT media_player
platform.  This simulator publishes a small TV backend (power, playback,
volume, mute and source) over MQTT.  `setup_tv_template.py` then creates a
standard Template media_player helper that maps those entities into
`media_player.kw_sim_tv`.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import signal
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

try:
    import paho.mqtt.client as mqtt
except ImportError:  # pragma: no cover - helpful message in real use
    mqtt = None  # type: ignore[assignment]


@dataclass
class Settings:
    host: str = "127.0.0.1"
    port: int = 1883
    username: str = ""
    password: str = ""
    discovery_prefix: str = "homeassistant"
    topic_prefix: str = "kinweave_sim"
    client_id: str = "kinweave-sim-devices"
    dynamic: bool = True
    sensor_interval: float = 5.0
    motion_interval: float = 25.0
    rooms: Optional[List[Dict[str, Any]]] = None


# Friendly labels used when devices are placed into a real home room.  Home
# Assistant prefixes MQTT entity names with the device name, so the device is
# named after the room (e.g. "客厅") and each entity supplies the device part
# (e.g. "空调" -> friendly name "客厅 空调").
ENTITY_LABELS: Dict[str, Dict[str, str]] = {
    "SwitchDevice": {"Channel 1": "开关1", "Channel 2": "开关2"},
    "PresenceDevice": {"Motion": "人体感应", "Illuminance": "光照", "Battery": "电量"},
    "AcDevice": {"Air Conditioner": "空调"},
    "TvCoreDevice": {
        "Power": "电视电源",
        "Playback": "播放",
        "Mute": "静音",
        "Volume": "音量",
        "Source": "输入源",
    },
    "ClimateSensorDevice": {"Temperature": "温度", "Humidity": "湿度"},
    "LightDevice": {"Ceiling Light": "吸顶灯"},
    "DoorDevice": {"Door": "门磁"},
    "CoverDevice": {"Curtain": "窗帘"},
    "PlugDevice": {
        "Plug": "插座",
        "Power": "功率",
        "Energy": "电量",
        "Voltage": "电压",
        "Current": "电流",
    },
    "FanDevice": {"Fan": "风扇"},
    "LockDevice": {"Front Door Lock": "入户门锁"},
}


def _env(name: str, default: Optional[str] = None) -> Optional[str]:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def load_settings(argv: Optional[List[str]] = None) -> tuple[Settings, argparse.Namespace]:
    parser = argparse.ArgumentParser(
        description="Publish standard Home Assistant MQTT discovery devices for KinWeave testing."
    )
    parser.add_argument(
        "--config",
        default=_env("KINWEAVE_SIM_CONFIG"),
        help="JSON config file (host, port, username, password, discovery_prefix, topic_prefix).",
    )
    parser.add_argument("--host", help="MQTT broker host (overrides config/env).")
    parser.add_argument("--port", type=int, help="MQTT broker port.")
    parser.add_argument("--username", help="MQTT username.")
    parser.add_argument("--password", help="MQTT password (prefer config file/env).")
    parser.add_argument("--discovery-prefix", help="HA MQTT discovery prefix (default: homeassistant).")
    parser.add_argument("--topic-prefix", help="State/command topic prefix (default: kinweave_sim).")
    parser.add_argument("--client-id", help="MQTT client id.")
    parser.add_argument("--sensor-interval", type=float, help="Dynamic sensor update interval in seconds.")
    parser.add_argument("--motion-interval", type=float, help="Motion pulse interval in seconds.")
    parser.add_argument("--static", action="store_true", help="Disable all dynamic updates.")
    parser.add_argument("--clean", action="store_true", help="Remove discovery configs and retained states, then exit.")
    parser.add_argument("--list", action="store_true", help="Print discovered device/entity summary and exit.")
    parser.add_argument(
        "--layout",
        default=_env("KINWEAVE_SIM_LAYOUT"),
        help="JSON room layout file (default: home_layout.json next to this script).",
    )
    parser.add_argument("--legacy", action="store_true", help="Use the original single-area KW Simulation device set.")
    args = parser.parse_args(argv)

    settings = Settings()
    if args.config:
        path = Path(args.config)
        if not path.exists():
            raise SystemExit(f"config file not found: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        for field_name in Settings.__dataclass_fields__:
            if field_name in data:
                setattr(settings, field_name, data[field_name])

    env_fields = {
        "host": "MQTT_HOST",
        "port": "MQTT_PORT",
        "username": "MQTT_USERNAME",
        "password": "MQTT_PASSWORD",
        "discovery_prefix": "MQTT_DISCOVERY_PREFIX",
        "topic_prefix": "MQTT_TOPIC_PREFIX",
        "client_id": "MQTT_CLIENT_ID",
    }
    for field_name, env_name in env_fields.items():
        if os.environ.get(env_name):
            setattr(settings, field_name, os.environ[env_name])
    if settings.port is not None:
        settings.port = int(settings.port)

    for field_name in (
        "host",
        "port",
        "username",
        "password",
        "discovery_prefix",
        "topic_prefix",
        "client_id",
    ):
        value = getattr(args, field_name)
        if value is not None:
            setattr(settings, field_name, value)
    if args.sensor_interval is not None:
        settings.sensor_interval = args.sensor_interval
    if args.motion_interval is not None:
        settings.motion_interval = args.motion_interval
    if args.static:
        settings.dynamic = False

    if not settings.username:
        settings.username = _env("MQTT_USERNAME", "") or ""
    if not settings.password:
        settings.password = _env("MQTT_PASSWORD", "") or ""

    layout_path: Optional[Path] = None
    if args.layout:
        layout_path = Path(args.layout)
    elif settings.rooms is None and not args.legacy:
        default_layout = Path(__file__).with_name("home_layout.json")
        if default_layout.exists():
            layout_path = default_layout
    if args.legacy:
        settings.rooms = None
    elif layout_path is not None:
        if not layout_path.exists():
            raise SystemExit(f"layout file not found: {layout_path}")
        layout_data = json.loads(layout_path.read_text(encoding="utf-8"))
        rooms = layout_data.get("rooms") if isinstance(layout_data, dict) else layout_data
        if not isinstance(rooms, list) or not rooms:
            raise SystemExit(f"layout file has no non-empty rooms list: {layout_path}")
        settings.rooms = rooms

    return settings, args


class SimDevice:
    key = "device"

    def __init__(
        self,
        sim: "Simulator",
        name: str,
        model: str,
        manufacturer: str = "KinWeave Sim",
    ) -> None:
        self.sim = sim
        self.model = model
        build_area = getattr(sim, "_build_area", None)
        self.room_mode = bool(build_area)
        self.area = build_area or "KW Simulation"
        self.namespace = (getattr(sim, "_build_namespace", "") or "") if self.room_mode else ""
        self.name = self.area if self.room_mode else name
        identifier = (
            f"kw_sim_{self.namespace}_{self.key}_device"
            if self.namespace
            else f"kw_sim_{self.key}_device"
        )
        self.device_info: Dict[str, Any] = {
            "identifiers": [identifier],
            "name": self.name,
            "manufacturer": manufacturer,
            "model": model,
            "sw_version": "1.0.0",
            "suggested_area": self.area,
        }
        self.initial_topics: List[str] = []

    def qualify_id(self, value: str) -> str:
        if not self.namespace:
            return value
        return f"{self.namespace}_{value}"

    def topic(self, suffix: str) -> str:
        prefix = self.sim.settings.topic_prefix
        if self.namespace:
            prefix = f"{prefix}/{self.namespace}"
        return f"{prefix}/{self.key}/{suffix}"

    def add_entity(
        self,
        platform: str,
        object_id: str,
        display_name: str,
        entity_id: str,
        config: Dict[str, Any],
        initial: Dict[str, str],
    ) -> None:
        object_id = self.qualify_id(object_id)
        domain, object_part = entity_id.split(".", 1)
        entity_id = f"{domain}.{self.qualify_id(object_part)}"
        if self.room_mode:
            display_name = ENTITY_LABELS.get(type(self).__name__, {}).get(display_name, display_name)
        cfg: Dict[str, Any] = {
            "name": display_name,
            "unique_id": object_id,
            "default_entity_id": entity_id,
            "availability_topic": self.sim.availability_topic,
            "device": self.device_info,
        }
        cfg.update(config)
        topic = f"{self.sim.settings.discovery_prefix}/{platform}/{object_id}/config"
        self.sim.discovery_payloads[topic] = cfg
        for state_topic, payload in initial.items():
            self.initial_topics.append(state_topic)
            self.sim.set_state(state_topic, payload)

    def add_command(self, suffix: str, handler: Callable[[str], None]) -> None:
        self.sim.command_handlers[self.topic(suffix)] = handler

    def set_state(self, suffix: str, payload: str) -> None:
        self.sim.set_state(self.topic(suffix), payload)

    def tick(self, now: float) -> None:
        return


class SwitchDevice(SimDevice):
    key = "switch"

    def __init__(self, sim: "Simulator") -> None:
        super().__init__(sim, "KW Sim Smart Switch", "KW-SW2")
        for channel, initial in (("1", "ON"), ("2", "OFF")):
            state_topic = self.topic(f"ch{channel}/state")
            command_topic = self.topic(f"ch{channel}/set")
            self.add_entity(
                "switch",
                f"kw_sim_switch_{channel}",
                f"Channel {channel}",
                f"switch.kw_sim_switch_{channel}",
                {
                    "state_topic": state_topic,
                    "command_topic": command_topic,
                },
                {state_topic: initial},
            )
            self.add_command(
                f"ch{channel}/set",
                lambda payload, state_topic=state_topic: self._set_switch(state_topic, payload),
            )

    def _set_switch(self, state_topic: str, payload: str) -> None:
        value = payload.strip().upper()
        if value not in ("ON", "OFF"):
            return
        self.sim.set_state(state_topic, value)


class PresenceDevice(SimDevice):
    key = "presence"

    def __init__(self, sim: "Simulator") -> None:
        super().__init__(sim, "KW Sim Presence Sensor", "KW-PIR1")
        self.motion_topic = self.topic("motion")
        self.illuminance_topic = self.topic("illuminance")
        self.battery_topic = self.topic("battery")

        self.add_entity(
            "binary_sensor",
            "kw_sim_presence_motion",
            "Motion",
            "binary_sensor.kw_sim_presence_motion",
            {
                "state_topic": self.motion_topic,
                "device_class": "motion",
                "payload_on": "ON",
                "payload_off": "OFF",
            },
            {self.motion_topic: "OFF"},
        )
        self.add_entity(
            "sensor",
            "kw_sim_presence_illuminance",
            "Illuminance",
            "sensor.kw_sim_presence_illuminance",
            {
                "state_topic": self.illuminance_topic,
                "unit_of_measurement": "lx",
                "device_class": "illuminance",
                "state_class": "measurement",
            },
            {self.illuminance_topic: "120.0"},
        )
        self.add_entity(
            "sensor",
            "kw_sim_presence_battery",
            "Battery",
            "sensor.kw_sim_presence_battery",
            {
                "state_topic": self.battery_topic,
                "unit_of_measurement": "%",
                "device_class": "battery",
                "state_class": "measurement",
                "entity_category": "diagnostic",
            },
            {self.battery_topic: "87"},
        )

        now = time.monotonic()
        self._next_motion_at = now + max(0.0, sim.settings.motion_interval)
        self._motion_until = 0.0
        self._next_sensor_at = now + max(0.1, sim.settings.sensor_interval)

    def tick(self, now: float) -> None:
        if not self.sim.settings.dynamic:
            return
        if self._motion_until and now >= self._motion_until:
            self.sim.set_state(self.motion_topic, "OFF")
            self._motion_until = 0.0
            self._next_motion_at = now + max(0.0, self.sim.settings.motion_interval)
        elif not self._motion_until and self.sim.settings.motion_interval > 0 and now >= self._next_motion_at:
            self.sim.set_state(self.motion_topic, "ON")
            self._motion_until = now + 5.0

        if now >= self._next_sensor_at:
            lux = 120.0 + 25.0 * math.sin(now / 55.0)
            self.sim.set_state(self.illuminance_topic, f"{lux:.1f}")
            self._next_sensor_at = now + max(0.1, self.sim.settings.sensor_interval)


class AcDevice(SimDevice):
    key = "ac"
    MODES = ["off", "auto", "cool", "heat", "dry", "fan_only"]
    FAN_MODES = ["auto", "low", "medium", "high"]
    SWING_MODES = ["off", "vertical", "horizontal", "both"]
    ACTION_MAP = {
        "off": "off",
        "auto": "idle",
        "cool": "cooling",
        "heat": "heating",
        "dry": "drying",
        "fan_only": "fan",
    }

    def __init__(self, sim: "Simulator") -> None:
        super().__init__(sim, "KW Sim Air Conditioner", "KW-AC1")
        self.mode_state = self.topic("mode/state")
        self.mode_command = self.topic("mode/set")
        self.target_temp_state = self.topic("target_temperature/state")
        self.target_temp_command = self.topic("target_temperature/set")
        self.current_temp_state = self.topic("current_temperature/state")
        self.current_humidity_state = self.topic("current_humidity/state")
        self.fan_state = self.topic("fan_mode/state")
        self.fan_command = self.topic("fan_mode/set")
        self.swing_state = self.topic("swing_mode/state")
        self.swing_command = self.topic("swing_mode/set")
        self.action_state = self.topic("action/state")

        self.add_entity(
            "climate",
            "kw_sim_ac",
            "Air Conditioner",
            "climate.kw_sim_ac",
            {
                "modes": self.MODES,
                "mode_command_topic": self.mode_command,
                "mode_state_topic": self.mode_state,
                "temperature_command_topic": self.target_temp_command,
                "temperature_state_topic": self.target_temp_state,
                "current_temperature_topic": self.current_temp_state,
                "current_humidity_topic": self.current_humidity_state,
                "fan_modes": self.FAN_MODES,
                "fan_mode_command_topic": self.fan_command,
                "fan_mode_state_topic": self.fan_state,
                "swing_modes": self.SWING_MODES,
                "swing_mode_command_topic": self.swing_command,
                "swing_mode_state_topic": self.swing_state,
                "action_topic": self.action_state,
                "temperature_unit": "C",
                "min_temp": 16,
                "max_temp": 30,
                "temp_step": 0.5,
                "precision": 0.5,
            },
            {
                self.mode_state: "cool",
                self.target_temp_state: "24.0",
                self.current_temp_state: "26.5",
                self.current_humidity_state: "48",
                self.fan_state: "auto",
                self.swing_state: "off",
                self.action_state: "cooling",
            },
        )
        self.add_command("mode/set", self._set_mode)
        self.add_command("target_temperature/set", self._set_target_temperature)
        self.add_command("fan_mode/set", self._set_fan_mode)
        self.add_command("swing_mode/set", self._set_swing_mode)

        self._next_sensor_at = time.monotonic() + max(0.1, sim.settings.sensor_interval)

    def _set_mode(self, payload: str) -> None:
        mode = payload.strip()
        if mode not in self.MODES:
            return
        self.sim.set_state(self.mode_state, mode)
        self.sim.set_state(self.action_state, self.ACTION_MAP[mode])

    def _set_target_temperature(self, payload: str) -> None:
        try:
            value = float(payload)
        except ValueError:
            return
        value = min(30.0, max(16.0, value))
        self.sim.set_state(self.target_temp_state, f"{value:.1f}")

    def _set_fan_mode(self, payload: str) -> None:
        mode = payload.strip()
        if mode in self.FAN_MODES:
            self.sim.set_state(self.fan_state, mode)

    def _set_swing_mode(self, payload: str) -> None:
        mode = payload.strip()
        if mode in self.SWING_MODES:
            self.sim.set_state(self.swing_state, mode)

    def tick(self, now: float) -> None:
        if not self.sim.settings.dynamic or now < self._next_sensor_at:
            return
        current = 26.5 + 0.7 * math.sin(now / 40.0)
        humidity = 48.0 + 4.0 * math.cos(now / 60.0)
        self.sim.set_state(self.current_temp_state, f"{current:.1f}")
        self.sim.set_state(self.current_humidity_state, f"{humidity:.0f}")
        self._next_sensor_at = now + max(0.1, self.sim.settings.sensor_interval)


class TvCoreDevice(SimDevice):
    key = "tv"

    def __init__(self, sim: "Simulator") -> None:
        super().__init__(sim, "KW Sim TV Core", "KW-TV-BACKEND")
        self.power_topic = self.topic("power/state")
        self.playback_topic = self.topic("playback/state")
        self.volume_topic = self.topic("volume/state")
        self.mute_topic = self.topic("mute/state")
        self.source_topic = self.topic("source/state")
        self.source_options = ["TV", "HDMI 1", "HDMI 2", "AV", "USB"]

        for object_id, display_name, entity_id, suffix, initial in (
            ("kw_sim_tv_power", "Power", "switch.kw_sim_tv_power", "power", "ON"),
            ("kw_sim_tv_playback", "Playback", "switch.kw_sim_tv_playback", "playback", "ON"),
            ("kw_sim_tv_mute", "Mute", "switch.kw_sim_tv_mute", "mute", "OFF"),
        ):
            state_topic = self.topic(f"{suffix}/state")
            command_topic = self.topic(f"{suffix}/set")
            self.add_entity(
                "switch",
                object_id,
                display_name,
                entity_id,
                {
                    "state_topic": state_topic,
                    "command_topic": command_topic,
                    "entity_category": "config",
                },
                {state_topic: initial},
            )
            self.add_command(
                f"{suffix}/set",
                lambda payload, state_topic=state_topic: self._set_boolean(state_topic, payload),
            )

        self.add_entity(
            "number",
            "kw_sim_tv_volume",
            "Volume",
            "number.kw_sim_tv_volume",
            {
                "state_topic": self.volume_topic,
                "command_topic": self.topic("volume/set"),
                "min": 0,
                "max": 100,
                "step": 5,
                "mode": "slider",
                "unit_of_measurement": "%",
                "entity_category": "config",
            },
            {self.volume_topic: "30"},
        )
        self.add_command("volume/set", self._set_volume)

        self.add_entity(
            "select",
            "kw_sim_tv_source",
            "Source",
            "select.kw_sim_tv_source",
            {
                "state_topic": self.source_topic,
                "command_topic": self.topic("source/set"),
                "options": self.source_options,
                "entity_category": "config",
            },
            {self.source_topic: "HDMI 1"},
        )
        self.add_command("source/set", self._set_source)

    def _set_boolean(self, state_topic: str, payload: str) -> None:
        value = payload.strip().upper()
        if value in ("ON", "OFF"):
            self.sim.set_state(state_topic, value)

    def _set_volume(self, payload: str) -> None:
        try:
            value = float(payload)
        except ValueError:
            return
        value = min(100.0, max(0.0, value))
        self.sim.set_state(self.volume_topic, f"{value:.0f}")

    def _set_source(self, payload: str) -> None:
        source = payload.strip()
        if source in self.source_options:
            self.sim.set_state(self.source_topic, source)


class ClimateSensorDevice(SimDevice):
    key = "climate"

    def __init__(self, sim: "Simulator") -> None:
        super().__init__(sim, "KW Sim Temperature & Humidity", "KW-TH1")
        self.temp_topic = self.topic("temperature/state")
        self.humidity_topic = self.topic("humidity/state")

        self.add_entity(
            "sensor",
            "kw_sim_temperature",
            "Temperature",
            "sensor.kw_sim_temperature",
            {
                "state_topic": self.temp_topic,
                "unit_of_measurement": "°C",
                "device_class": "temperature",
                "state_class": "measurement",
            },
            {self.temp_topic: "24.6"},
        )
        self.add_entity(
            "sensor",
            "kw_sim_humidity",
            "Humidity",
            "sensor.kw_sim_humidity",
            {
                "state_topic": self.humidity_topic,
                "unit_of_measurement": "%",
                "device_class": "humidity",
                "state_class": "measurement",
            },
            {self.humidity_topic: "52"},
        )
        self._next_sensor_at = time.monotonic() + max(0.1, sim.settings.sensor_interval)

    def tick(self, now: float) -> None:
        if not self.sim.settings.dynamic or now < self._next_sensor_at:
            return
        temperature = 24.5 + 0.5 * math.sin(now / 45.0)
        humidity = 52.0 + 4.0 * math.cos(now / 65.0)
        self.sim.set_state(self.temp_topic, f"{temperature:.1f}")
        self.sim.set_state(self.humidity_topic, f"{humidity:.0f}")
        self._next_sensor_at = now + max(0.1, self.sim.settings.sensor_interval)


class LightDevice(SimDevice):
    key = "light"

    def __init__(self, sim: "Simulator") -> None:
        super().__init__(sim, "KW Sim Ceiling Light", "KW-LT1")
        self.state_topic = self.topic("state")
        self.state_command = self.topic("set")
        self.brightness_topic = self.topic("brightness/state")
        self.brightness_command = self.topic("brightness/set")
        self.color_temp_topic = self.topic("color_temp/state")
        self.color_temp_command = self.topic("color_temp/set")

        self.add_entity(
            "light",
            "kw_sim_light",
            "Ceiling Light",
            "light.kw_sim_light",
            {
                "state_topic": self.state_topic,
                "command_topic": self.state_command,
                "brightness_state_topic": self.brightness_topic,
                "brightness_command_topic": self.brightness_command,
                "brightness_scale": 255,
                "color_temp_state_topic": self.color_temp_topic,
                "color_temp_command_topic": self.color_temp_command,
                "color_temp_kelvin": True,
                "min_kelvin": 2000,
                "max_kelvin": 6500,
            },
            {
                self.state_topic: "ON",
                self.brightness_topic: "180",
                self.color_temp_topic: "3000",
            },
        )
        self.add_command("set", self._set_state)
        self.add_command("brightness/set", self._set_brightness)
        self.add_command("color_temp/set", self._set_color_temp)

    def _set_state(self, payload: str) -> None:
        value = payload.strip().upper()
        if value in ("ON", "OFF"):
            self.sim.set_state(self.state_topic, value)

    def _set_brightness(self, payload: str) -> None:
        try:
            value = int(float(payload))
        except ValueError:
            return
        value = min(255, max(0, value))
        self.sim.set_state(self.brightness_topic, str(value))
        if self.sim.states.get(self.state_topic) != "ON":
            self.sim.set_state(self.state_topic, "ON")

    def _set_color_temp(self, payload: str) -> None:
        try:
            value = int(float(payload))
        except ValueError:
            return
        value = min(6500, max(2000, value))
        self.sim.set_state(self.color_temp_topic, str(value))
        if self.sim.states.get(self.state_topic) != "ON":
            self.sim.set_state(self.state_topic, "ON")


class DoorDevice(SimDevice):
    key = "door"

    def __init__(self, sim: "Simulator") -> None:
        super().__init__(sim, "KW Sim Door Sensor", "KW-DS1")
        self.state_topic = self.topic("state")
        self.add_entity(
            "binary_sensor",
            "kw_sim_door",
            "Door",
            "binary_sensor.kw_sim_door",
            {
                "state_topic": self.state_topic,
                "device_class": "door",
                "payload_on": "ON",
                "payload_off": "OFF",
            },
            {self.state_topic: "OFF"},
        )


class CoverDevice(SimDevice):
    key = "cover"

    def __init__(self, sim: "Simulator") -> None:
        super().__init__(sim, "KW Sim Curtain", "KW-CUR1")
        self.state_topic = self.topic("state")
        self.state_command = self.topic("set")
        self.position_topic = self.topic("position")
        self.position_command = self.topic("position/set")

        self.add_entity(
            "cover",
            "kw_sim_curtain",
            "Curtain",
            "cover.kw_sim_curtain",
            {
                "state_topic": self.state_topic,
                "command_topic": self.state_command,
                "position_topic": self.position_topic,
                "set_position_topic": self.position_command,
                "payload_open": "OPEN",
                "payload_close": "CLOSE",
                "payload_stop": "STOP",
                "position_open": 100,
                "position_closed": 0,
                "device_class": "curtain",
            },
            {
                self.state_topic: "open",
                self.position_topic: "100",
            },
        )
        self.add_command("set", self._set_command)
        self.add_command("position/set", self._set_position)

    def _set_command(self, payload: str) -> None:
        command = payload.strip().upper()
        if command == "OPEN":
            self.sim.set_state(self.position_topic, "100")
            self.sim.set_state(self.state_topic, "open")
        elif command == "CLOSE":
            self.sim.set_state(self.position_topic, "0")
            self.sim.set_state(self.state_topic, "closed")
        elif command == "STOP":
            position = self._current_position()
            self.sim.set_state(self.state_topic, "closed" if position <= 0 else "open")

    def _set_position(self, payload: str) -> None:
        try:
            position = float(payload)
        except ValueError:
            return
        position = min(100.0, max(0.0, position))
        self.sim.set_state(self.position_topic, f"{position:.0f}")
        self.sim.set_state(self.state_topic, "closed" if position <= 0 else "open")

    def _current_position(self) -> float:
        try:
            return float(self.sim.states.get(self.position_topic, "0"))
        except ValueError:
            return 0.0


class PlugDevice(SimDevice):
    key = "plug"

    def __init__(self, sim: "Simulator") -> None:
        super().__init__(sim, "KW Sim Smart Plug", "KW-PLUG1")
        self.switch_state = self.topic("switch/state")
        self.switch_command = self.topic("switch/set")
        self.power_topic = self.topic("power/state")
        self.energy_topic = self.topic("energy/state")
        self.voltage_topic = self.topic("voltage/state")
        self.current_topic = self.topic("current/state")

        self.add_entity(
            "switch",
            "kw_sim_plug",
            "Plug",
            "switch.kw_sim_plug",
            {
                "state_topic": self.switch_state,
                "command_topic": self.switch_command,
            },
            {self.switch_state: "ON"},
        )
        self.add_entity(
            "sensor",
            "kw_sim_plug_power",
            "Power",
            "sensor.kw_sim_plug_power",
            {
                "state_topic": self.power_topic,
                "unit_of_measurement": "W",
                "device_class": "power",
                "state_class": "measurement",
            },
            {self.power_topic: "52.3"},
        )
        self.add_entity(
            "sensor",
            "kw_sim_plug_energy",
            "Energy",
            "sensor.kw_sim_plug_energy",
            {
                "state_topic": self.energy_topic,
                "unit_of_measurement": "kWh",
                "device_class": "energy",
                "state_class": "total_increasing",
            },
            {self.energy_topic: "12.345"},
        )
        self.add_entity(
            "sensor",
            "kw_sim_plug_voltage",
            "Voltage",
            "sensor.kw_sim_plug_voltage",
            {
                "state_topic": self.voltage_topic,
                "unit_of_measurement": "V",
                "device_class": "voltage",
                "state_class": "measurement",
            },
            {self.voltage_topic: "230.2"},
        )
        self.add_entity(
            "sensor",
            "kw_sim_plug_current",
            "Current",
            "sensor.kw_sim_plug_current",
            {
                "state_topic": self.current_topic,
                "unit_of_measurement": "A",
                "device_class": "current",
                "state_class": "measurement",
            },
            {self.current_topic: "0.23"},
        )
        self.add_command("switch/set", self._set_switch)
        self._next_sensor_at = time.monotonic() + max(0.1, sim.settings.sensor_interval)

    def _set_switch(self, payload: str) -> None:
        value = payload.strip().upper()
        if value not in ("ON", "OFF"):
            return
        self.sim.set_state(self.switch_state, value)
        if value == "ON":
            self.sim.set_state(self.power_topic, "52.3")
            self.sim.set_state(self.current_topic, "0.23")
        else:
            self.sim.set_state(self.power_topic, "0.0")
            self.sim.set_state(self.current_topic, "0.0")

    def tick(self, now: float) -> None:
        if not self.sim.settings.dynamic or now < self._next_sensor_at:
            return
        dt = max(0.1, self.sim.settings.sensor_interval)
        if self.sim.states.get(self.switch_state) == "ON":
            power = 52.3 + 1.5 * math.sin(now / 25.0)
            self.sim.set_state(self.power_topic, f"{power:.1f}")
            try:
                energy = float(self.sim.states.get(self.energy_topic, "0"))
            except ValueError:
                energy = 0.0
            energy += power * dt / 3_600_000.0
            self.sim.set_state(self.energy_topic, f"{energy:.4f}")
        self._next_sensor_at = now + dt


class FanDevice(SimDevice):
    key = "fan"

    def __init__(self, sim: "Simulator") -> None:
        super().__init__(sim, "KW Sim Fan", "KW-FAN1")
        self.state_topic = self.topic("state")
        self.state_command = self.topic("set")
        self.percentage_topic = self.topic("percentage/state")
        self.percentage_command = self.topic("percentage/set")

        self.add_entity(
            "fan",
            "kw_sim_fan",
            "Fan",
            "fan.kw_sim_fan",
            {
                "state_topic": self.state_topic,
                "command_topic": self.state_command,
                "percentage_state_topic": self.percentage_topic,
                "percentage_command_topic": self.percentage_command,
                "speed_range_min": 1,
                "speed_range_max": 4,
            },
            {
                self.state_topic: "OFF",
                self.percentage_topic: "0",
            },
        )
        self.add_command("set", self._set_state)
        self.add_command("percentage/set", self._set_percentage)

    def _set_state(self, payload: str) -> None:
        value = payload.strip().upper()
        if value in ("ON", "OFF"):
            self.sim.set_state(self.state_topic, value)

    def _set_percentage(self, payload: str) -> None:
        try:
            percentage = int(float(payload))
        except ValueError:
            return
        percentage = min(100, max(0, percentage))
        self.sim.set_state(self.percentage_topic, str(percentage))
        self.sim.set_state(self.state_topic, "ON" if percentage > 0 else "OFF")


class LockDevice(SimDevice):
    key = "lock"

    def __init__(self, sim: "Simulator") -> None:
        super().__init__(sim, "KW Sim Door Lock", "KW-LOCK1")
        self.state_topic = self.topic("state")
        self.command_topic = self.topic("set")
        self.add_entity(
            "lock",
            "kw_sim_lock",
            "Front Door Lock",
            "lock.kw_sim_lock",
            {
                "state_topic": self.state_topic,
                "command_topic": self.command_topic,
                "payload_lock": "LOCK",
                "payload_unlock": "UNLOCK",
                "state_locked": "LOCKED",
                "state_unlocked": "UNLOCKED",
            },
            {self.state_topic: "LOCKED"},
        )
        self.add_command("set", self._set_state)

    def _set_state(self, payload: str) -> None:
        command = payload.strip().upper()
        if command == "LOCK":
            self.sim.set_state(self.state_topic, "LOCKED")
        elif command == "UNLOCK":
            self.sim.set_state(self.state_topic, "UNLOCKED")


DEVICE_CLASSES = {
    "switch": SwitchDevice,
    "presence": PresenceDevice,
    "ac": AcDevice,
    "tv": TvCoreDevice,
    "climate": ClimateSensorDevice,
    "light": LightDevice,
    "door": DoorDevice,
    "cover": CoverDevice,
    "plug": PlugDevice,
    "fan": FanDevice,
    "lock": LockDevice,
}


class Simulator:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.availability_topic = f"{settings.topic_prefix}/availability"
        self.discovery_payloads: Dict[str, Dict[str, Any]] = {}
        self.states: Dict[str, str] = {}
        self.command_handlers: Dict[str, Callable[[str], None]] = {}
        self.devices: List[SimDevice] = []
        self.client: Optional["mqtt.Client"] = None
        self.connected = threading.Event()
        self.connection_failed = False
        self.stop_event = threading.Event()
        self._build_area: Optional[str] = None
        self._build_namespace = ""

        self._build_devices()

    def _build_devices(self) -> None:
        if not self.settings.rooms:
            self.devices.extend(
                [
                    SwitchDevice(self),
                    PresenceDevice(self),
                    AcDevice(self),
                    TvCoreDevice(self),
                    ClimateSensorDevice(self),
                    LightDevice(self),
                    DoorDevice(self),
                    CoverDevice(self),
                    PlugDevice(self),
                    FanDevice(self),
                    LockDevice(self),
                ]
            )
            return

        seen: set[tuple[type[SimDevice], str]] = set()
        for room in self.settings.rooms:
            if not isinstance(room, dict):
                raise SystemExit("each room entry must be an object")
            area = str(room.get("area") or "").strip()
            namespace = str(room.get("namespace") or "").strip()
            device_types = room.get("devices") or []
            if not area:
                raise SystemExit("each room entry needs a non-empty 'area'")
            if not isinstance(device_types, list) or not device_types:
                raise SystemExit(f"room {area!r} needs a non-empty 'devices' list")
            self._build_area = area
            self._build_namespace = namespace
            for device_type in device_types:
                cls = DEVICE_CLASSES.get(str(device_type))
                if cls is None:
                    raise SystemExit(
                        f"unknown simulated device type {device_type!r} in room {area!r}"
                    )
                marker = (cls, namespace)
                if marker in seen:
                    raise SystemExit(
                        f"duplicate device {device_type!r} with namespace {namespace!r}"
                    )
                seen.add(marker)
                self.devices.append(cls(self))
        self._build_area = None
        self._build_namespace = ""

    def set_state(self, topic: str, payload: str) -> None:
        self.states[topic] = str(payload)
        if self.client is not None and self.connected.is_set():
            self.client.publish(topic, payload, qos=0, retain=True)

    def _on_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        failed = bool(getattr(reason_code, "is_failure", False))
        print(f"MQTT connected: {reason_code}", flush=True)
        if failed:
            self.connection_failed = True
            self.connected.set()
            return
        self.connected.set()
        client.publish(self.availability_topic, "online", qos=1, retain=True)
        for topic, payload in sorted(self.discovery_payloads.items()):
            client.publish(topic, json.dumps(payload, ensure_ascii=False), qos=1, retain=True)
        for topic, payload in sorted(self.states.items()):
            client.publish(topic, payload, qos=0, retain=True)
        for topic in sorted(self.command_handlers):
            client.subscribe(topic, qos=0)
        print(
            f"Published {len(self.discovery_payloads)} discovery configs, "
            f"{len(self.states)} state topics, {len(self.command_handlers)} command topics.",
            flush=True,
        )

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties=None) -> None:
        self.connected.clear()
        print(f"MQTT disconnected: {reason_code}", flush=True)

    def _on_message(self, client, userdata, message) -> None:
        topic = message.topic
        handler = self.command_handlers.get(topic)
        if handler is None:
            return
        payload = message.payload.decode("utf-8", "replace")
        print(f"command {topic} = {payload!r}", flush=True)
        try:
            handler(payload)
        except Exception as exc:  # keep the simulator alive even if a handler fails
            print(f"command handler failed for {topic}: {exc}", flush=True)

    def connect(self) -> None:
        if mqtt is None:
            raise SystemExit("paho-mqtt is required: pip install -r requirements.txt")
        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=self.settings.client_id,
            protocol=mqtt.MQTTv311,
        )
        if self.settings.username:
            client.username_pw_set(self.settings.username, self.settings.password or None)
        client.will_set(self.availability_topic, "offline", qos=1, retain=True)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        client.reconnect_delay_set(min_delay=1, max_delay=30)
        self.client = client
        print(
            f"Connecting to MQTT {self.settings.host}:{self.settings.port} "
            f"as {self.settings.client_id!r}",
            flush=True,
        )
        client.connect(self.settings.host, self.settings.port, keepalive=30)
        client.loop_start()
        if not self.connected.wait(20):
            raise RuntimeError("timed out waiting for MQTT connection")
        if self.connection_failed:
            raise RuntimeError("MQTT connection was rejected (check credentials)")
        print("MQTT ready.", flush=True)

    def run(self) -> None:
        try:
            while not self.stop_event.is_set():
                now = time.monotonic()
                for device in self.devices:
                    device.tick(now)
                time.sleep(0.5)
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        if self.client is None:
            return
        try:
            if self.connected.is_set():
                self.client.publish(self.availability_topic, "offline", qos=1, retain=True)
                time.sleep(0.2)
            self.client.disconnect()
            self.client.loop_stop()
        finally:
            self.connected.clear()

    def cleanup(self) -> None:
        if self.client is None:
            return
        try:
            for topic in sorted(self.discovery_payloads):
                self.client.publish(topic, "", qos=1, retain=True)
            for topic in sorted(self.states):
                self.client.publish(topic, "", qos=0, retain=True)
            self.client.publish(self.availability_topic, "", qos=1, retain=True)
            time.sleep(1.0)
        finally:
            self.shutdown()

    def print_summary(self) -> None:
        for device in self.devices:
            print(f"{device.name} [{device.key}] ({device.model})")
        print(f"Discovery configs: {len(self.discovery_payloads)}")
        print(f"State topics: {len(self.states)}")
        print(f"Command topics: {len(self.command_handlers)}")
        for topic in sorted(self.discovery_payloads):
            print(f"  discovery {topic}")
        for topic in sorted(self.command_handlers):
            print(f"  command {topic}")


def main(argv: Optional[List[str]] = None) -> int:
    settings, args = load_settings(argv)
    sim = Simulator(settings)

    if args.list:
        print(f"Discovery prefix: {settings.discovery_prefix}")
        print(f"Topic prefix: {settings.topic_prefix}")
        sim.print_summary()
        return 0

    print(
        f"KinWeave simulator: {settings.host}:{settings.port}, "
        f"discovery={settings.discovery_prefix}, topics={settings.topic_prefix}, "
        f"dynamic={settings.dynamic}",
        flush=True,
    )
    sim.connect()

    if args.clean:
        sim.cleanup()
        print("Discovery configs and retained states cleared.", flush=True)
        return 0

    def request_stop(signum=None, frame=None) -> None:
        sim.stop_event.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    print("Simulator running. Press Ctrl+C to stop.", flush=True)
    sim.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
