"""Generic capability derivation from Home Assistant entities.

This module deliberately contains *no per-device or per-integration rules*.
A new device exposing a standard Home Assistant domain immediately gets the
same generic controls.  New properties are derived from entity attributes and
``supported_features`` bitmasks, so adding a light/switch/cover/sensor never
requires a code change here.

Capability names are semantic actions rather than raw service names; KinWeave
clients can use them as UI hints and still call any HA service through the
service API (which works for previously unknown device types too).
"""

from __future__ import annotations

from typing import Any


def _int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _string_set(value: Any) -> set[str]:
    if isinstance(value, (list, tuple, set, frozenset)):
        return {str(item) for item in value}
    return set()


# Home Assistant supported_features bits (the stable subset used for hints).
_LIGHT_BRIGHTNESS_LEGACY = 1
_LIGHT_COLOR_TEMP_LEGACY = 2
_LIGHT_EFFECT = 4
_LIGHT_COLOR_LEGACY = 16

_FAN_SET_SPEED = 1
_FAN_OSCILLATE = 2
_FAN_DIRECTION = 4
_FAN_PRESET_MODE = 8

_COVER_SET_POSITION = 4
_COVER_OPEN_TILT = 16
_COVER_CLOSE_TILT = 32
_COVER_SET_TILT_POSITION = 64
_COVER_STOP_TILT = 128

_CLIMATE_TARGET_TEMPERATURE = 1
_CLIMATE_TARGET_TEMPERATURE_RANGE = 2
_CLIMATE_TARGET_HUMIDITY = 4
_CLIMATE_FAN_MODE = 8
_CLIMATE_PRESET_MODE = 16
_CLIMATE_SWING_MODE = 32
_CLIMATE_TURN_ON = 128
_CLIMATE_TURN_OFF = 256

_LOCK_OPEN = 1

_MEDIA_PAUSE = 1
_MEDIA_VOLUME_SET = 4
_MEDIA_VOLUME_MUTE = 8
_MEDIA_PREVIOUS_TRACK = 16
_MEDIA_NEXT_TRACK = 32
_MEDIA_TURN_ON = 128
_MEDIA_TURN_OFF = 256
_MEDIA_VOLUME_STEP = 1024
_MEDIA_SELECT_SOURCE = 2048
_MEDIA_STOP = 4096
_MEDIA_PLAY = 16384

_VACUUM_TURN_ON = 1
_VACUUM_TURN_OFF = 2
_VACUUM_PAUSE = 4
_VACUUM_STOP = 8
_VACUUM_RETURN_HOME = 16
_VACUUM_FAN_SPEED = 32
_VACUUM_START = 4096
_VACUUM_LOCATE = 32768

_HUMIDIFIER_TARGET_HUMIDITY = 1
_HUMIDIFIER_MODES = 2

_ON_OFF_DOMAINS = {
    "switch",
    "input_boolean",
    "siren",
    "automation",
    "script",
    "light",
    "fan",
    "humidifier",
    "water_heater",
}


def derive_capabilities(domain: str, attributes: Any) -> list[str]:
    """Return a deduplicated, ordered list of semantic capabilities."""
    attrs: dict[str, Any] = attributes if isinstance(attributes, dict) else {}
    feature = _int(attrs.get("supported_features"))
    capabilities: list[str] = []

    def add(*names: str) -> None:
        for name in names:
            if name not in capabilities:
                capabilities.append(name)

    # ---- on/off style domains ------------------------------------------------
    if domain in _ON_OFF_DOMAINS:
        add("turn_on", "turn_off", "toggle")

    if domain == "light":
        color_modes = _string_set(attrs.get("supported_color_modes"))
        brightness_modes = {
            "brightness",
            "color_temp",
            "hs",
            "xy",
            "rgb",
            "rgbw",
            "rgbww",
        }
        if (
            attrs.get("brightness") is not None
            or feature & _LIGHT_BRIGHTNESS_LEGACY
            or color_modes & brightness_modes
        ):
            add("set_brightness")
        if color_modes & {"color_temp"} or feature & _LIGHT_COLOR_TEMP_LEGACY:
            add("set_color_temp")
        if color_modes & {"hs", "xy", "rgb", "rgbw", "rgbww"} or feature & _LIGHT_COLOR_LEGACY:
            add("set_color")
        if attrs.get("effect_list") or feature & _LIGHT_EFFECT:
            add("set_effect")

    elif domain == "fan":
        if attrs.get("percentage") is not None or feature & _FAN_SET_SPEED:
            add("set_percentage")
        if attrs.get("oscillating") is not None or feature & _FAN_OSCILLATE:
            add("oscillate")
        if attrs.get("direction") is not None or feature & _FAN_DIRECTION:
            add("set_direction")
        if attrs.get("preset_modes") or feature & _FAN_PRESET_MODE:
            add("set_preset_mode")

    elif domain in {"cover", "valve"}:
        add("open", "close", "stop")
        if (
            attrs.get("current_position") is not None
            or attrs.get("current_valve_position") is not None
            or feature & _COVER_SET_POSITION
        ):
            add("set_position")
        if (
            attrs.get("current_tilt_position") is not None
            or feature & _COVER_SET_TILT_POSITION
        ):
            add("set_tilt_position")
        if feature & (_COVER_OPEN_TILT | _COVER_CLOSE_TILT | _COVER_STOP_TILT):
            add("open_tilt", "close_tilt", "stop_tilt")

    elif domain == "lock":
        add("lock", "unlock")
        if feature & _LOCK_OPEN:
            add("open")

    elif domain == "climate":
        if (
            attrs.get("temperature") is not None
            or attrs.get("target_temp_high") is not None
            or attrs.get("target_temp_low") is not None
            or feature & (_CLIMATE_TARGET_TEMPERATURE | _CLIMATE_TARGET_TEMPERATURE_RANGE)
        ):
            add("set_temperature")
        if attrs.get("hvac_modes"):
            add("set_hvac_mode")
        if attrs.get("fan_modes") or feature & _CLIMATE_FAN_MODE:
            add("set_fan_mode")
        if attrs.get("preset_modes") or feature & _CLIMATE_PRESET_MODE:
            add("set_preset_mode")
        if attrs.get("swing_modes") or feature & _CLIMATE_SWING_MODE:
            add("set_swing_mode")
        if attrs.get("target_humidity") is not None or feature & _CLIMATE_TARGET_HUMIDITY:
            add("set_humidity")
        if feature & _CLIMATE_TURN_ON:
            add("turn_on")
        if feature & _CLIMATE_TURN_OFF:
            add("turn_off")

    elif domain == "water_heater":
        if attrs.get("temperature") is not None:
            add("set_temperature")
        if attrs.get("operation_list") or attrs.get("operation_modes"):
            add("set_operation_mode")
        if attrs.get("away_mode") is not None:
            add("set_away_mode")

    elif domain == "humidifier":
        if attrs.get("target_humidity") is not None or feature & _HUMIDIFIER_TARGET_HUMIDITY:
            add("set_humidity")
        if attrs.get("modes") or attrs.get("available_modes") or feature & _HUMIDIFIER_MODES:
            add("set_mode")

    elif domain == "media_player":
        if feature & _MEDIA_TURN_ON:
            add("turn_on")
        if feature & _MEDIA_TURN_OFF:
            add("turn_off")
        if feature & _MEDIA_PAUSE:
            add("play_pause")
        if feature & _MEDIA_PLAY:
            add("play")
        if feature & _MEDIA_STOP:
            add("stop")
        if attrs.get("volume_level") is not None or feature & _MEDIA_VOLUME_SET:
            add("set_volume")
        if attrs.get("is_volume_muted") is not None or feature & _MEDIA_VOLUME_MUTE:
            add("mute")
        if feature & _MEDIA_PREVIOUS_TRACK:
            add("previous")
        if feature & _MEDIA_NEXT_TRACK:
            add("next")
        if attrs.get("source_list") or feature & _MEDIA_SELECT_SOURCE:
            add("select_source")

    elif domain == "vacuum":
        if feature & (_VACUUM_TURN_ON | _VACUUM_START):
            add("start")
        if feature & _VACUUM_PAUSE:
            add("pause")
        if feature & _VACUUM_STOP:
            add("stop")
        if feature & _VACUUM_RETURN_HOME:
            add("return_home")
        if attrs.get("fan_speed_list") or feature & _VACUUM_FAN_SPEED:
            add("set_fan_speed")
        if feature & _VACUUM_LOCATE:
            add("locate")
        if feature & _VACUUM_TURN_OFF:
            add("turn_off")

    elif domain == "alarm_control_panel":
        add("disarm", "arm_home", "arm_away")

    elif domain == "automation":
        add("trigger")

    elif domain in {"scene"}:
        add("activate")

    elif domain in {"script"}:
        add("activate")

    elif domain in {"button", "input_button"}:
        add("press")

    elif domain in {"select", "input_select"}:
        add("select_option")

    elif domain in {"number", "input_number"}:
        add("set_value")

    elif domain in {"text", "input_text"}:
        add("set_value")

    # Sensors, binary sensors, trackers, weather, calendars and unknown domains
    # are readable through the generic state/service APIs; no specific UI
    # capability is claimed for them.
    return capabilities
