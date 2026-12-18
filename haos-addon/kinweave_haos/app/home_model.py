"""Home Assistant -> KinWeave normalized home model.

The model is built from the HA registry WebSocket commands plus live states.
It intentionally performs no per-device configuration: any entity exposed by
Home Assistant appears automatically, grouped by its real area/device, and
gets generic capabilities derived from its domain and attributes.
"""

from __future__ import annotations

import threading
import time
from typing import Any

from .capabilities import derive_capabilities
from .config import ADDON_VERSION, Options, utc_now
from .ha_client import HAError, HAHomeClient


class HomeModel:
    """Caches registry metadata and a short-lived normalized snapshot."""

    def __init__(self, client: HAHomeClient, options: Options):
        self.client = client
        self.options = options
        self._lock = threading.RLock()
        self._build_lock = threading.Lock()

        self._snapshot: dict[str, Any] | None = None
        self._snapshot_at = 0.0

        self._registries: dict[str, list[dict[str, Any]]] = {
            "areas": [],
            "floors": [],
            "devices": [],
            "entities": [],
        }
        self._registries_at = 0.0
        self._registries_failed_at = 0.0
        self._registry_error: str | None = None

        self._config: dict[str, Any] = {}
        self._config_at = 0.0

        self._services: list[dict[str, Any]] | None = None
        self._services_at = 0.0

    # ---- cached source data ---------------------------------------------------

    def _load_registries(self) -> tuple[dict[str, list[dict[str, Any]]], str | None]:
        now = time.monotonic()
        with self._lock:
            fresh = (
                self._registries_at
                and now - self._registries_at < max(5, self.options.refresh_seconds)
            )
            if fresh:
                return self._registries, self._registry_error
            # Avoid hammering a down WebSocket proxy on every request.
            if now - self._registries_failed_at < 5.0:
                return self._registries, self._registry_error

        try:
            fetched = self.client.fetch_registries()
        except HAError as exc:
            with self._lock:
                self._registries_failed_at = now
                self._registry_error = str(exc)
            return self._registries, str(exc)

        with self._lock:
            self._registries = fetched
            self._registries_at = now
            self._registries_failed_at = 0.0
            self._registry_error = None
        return self._registries, None

    def _load_config(self) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            if self._config_at and now - self._config_at < 300.0:
                return self._config

        try:
            fetched = self.client.get_config()
        except HAError:
            with self._lock:
                return self._config

        with self._lock:
            self._config = fetched
            self._config_at = now
        return fetched

    # ---- snapshot -------------------------------------------------------------

    def snapshot(self, force: bool = False) -> dict[str, Any]:
        now = time.monotonic()
        ttl = float(self.options.state_cache_seconds)
        with self._lock:
            if (
                not force
                and self._snapshot is not None
                and ttl > 0
                and now - self._snapshot_at < ttl
            ):
                result = dict(self._snapshot)
                result["cached"] = True
                return result

        with self._build_lock:
            now = time.monotonic()
            with self._lock:
                if (
                    not force
                    and self._snapshot is not None
                    and ttl > 0
                    and now - self._snapshot_at < ttl
                ):
                    result = dict(self._snapshot)
                    result["cached"] = True
                    return result

            payload = self._build_snapshot()
            with self._lock:
                self._snapshot = payload
                self._snapshot_at = time.monotonic()
            result = dict(payload)
            result["cached"] = False
            return result

    def _build_snapshot(self) -> dict[str, Any]:
        started = time.monotonic()
        registries, registry_error = self._load_registries()
        config = self._load_config()
        states = self.client.get_states()

        area_by_id: dict[str, dict[str, Any]] = {}
        for row in registries.get("areas", []):
            area_id = row.get("area_id") or row.get("id")
            if area_id:
                area_by_id[str(area_id)] = row

        floor_by_id: dict[str, dict[str, Any]] = {}
        for row in registries.get("floors", []):
            floor_id = row.get("floor_id") or row.get("id")
            if floor_id:
                floor_by_id[str(floor_id)] = row

        device_by_id: dict[str, dict[str, Any]] = {}
        for row in registries.get("devices", []):
            device_id = row.get("id")
            if device_id:
                device_by_id[str(device_id)] = row

        registry_entity_by_id: dict[str, dict[str, Any]] = {}
        for row in registries.get("entities", []):
            entity_id = row.get("entity_id")
            if entity_id:
                registry_entity_by_id[str(entity_id)] = row

        state_by_id: dict[str, dict[str, Any]] = {}
        for row in states:
            entity_id = row.get("entity_id")
            if entity_id:
                state_by_id[str(entity_id)] = row

        allowed = self.options.allowed_domains
        entity_rows: list[dict[str, Any]] = []
        by_domain: dict[str, int] = {}
        devices_with_entities: dict[str, set[str]] = {}
        device_integrations: dict[str, set[str]] = {}
        area_entity_count: dict[str, int] = {}
        area_device_ids: dict[str, set[str]] = {}

        all_entity_ids = sorted(set(registry_entity_by_id) | set(state_by_id))
        for entity_id in all_entity_ids:
            domain = entity_id.split(".", 1)[0] if "." in entity_id else ""
            if not domain:
                continue
            if allowed and domain not in allowed:
                continue

            reg = registry_entity_by_id.get(entity_id) or {}
            state_obj = state_by_id.get(entity_id)
            attrs = (state_obj.get("attributes") if state_obj else None) or {}
            if not isinstance(attrs, dict):
                attrs = {}

            state_value = state_obj.get("state") if state_obj else None
            name = (
                attrs.get("friendly_name")
                or reg.get("name")
                or reg.get("original_name")
                or entity_id
            )

            device_id = reg.get("device_id")
            device = device_by_id.get(device_id) if device_id else None
            area_id = reg.get("area_id") or (device.get("area_id") if device else None)
            area = area_by_id.get(area_id) if area_id else None
            floor_id = area.get("floor_id") if area else None
            floor = floor_by_id.get(floor_id) if floor_id else None
            device_name = (
                (device.get("name_by_user") or device.get("name")) if device else None
            )
            platform = reg.get("platform")
            if device_id:
                devices_with_entities.setdefault(device_id, set()).add(entity_id)
                if platform:
                    device_integrations.setdefault(device_id, set()).add(str(platform))
            if area_id:
                area_entity_count[area_id] = area_entity_count.get(area_id, 0) + 1
                if device_id:
                    area_device_ids.setdefault(area_id, set()).add(device_id)

            capabilities = derive_capabilities(domain, attrs)
            if capabilities:
                capabilities.sort(
                    key=lambda name: (_CAPABILITY_ORDER.get(name, 999), name)
                )

            entity_rows.append(
                {
                    "entity_id": entity_id,
                    "name": name,
                    "original_name": reg.get("original_name"),
                    "domain": domain,
                    "device_id": device_id,
                    "device_name": device_name,
                    "area_id": area_id,
                    "area_name": area.get("name") if area else None,
                    "floor_id": floor_id,
                    "floor_name": floor.get("name") if floor else None,
                    "platform": platform,
                    "entity_category": reg.get("entity_category"),
                    "state": state_value,
                    "state_exists": state_obj is not None,
                    "available": state_obj is not None and state_value != "unavailable",
                    "unit": attrs.get("unit_of_measurement"),
                    "device_class": (
                        attrs.get("device_class")
                        or reg.get("device_class")
                        or reg.get("original_device_class")
                    ),
                    "state_class": attrs.get("state_class"),
                    "icon": attrs.get("icon") or reg.get("icon"),
                    "supported_features": attrs.get("supported_features"),
                    "capabilities": capabilities,
                    "attributes": attrs,
                    "hidden": bool(reg.get("hidden_by")),
                    "disabled": bool(reg.get("disabled_by")),
                    "last_changed": state_obj.get("last_changed") if state_obj else None,
                    "last_updated": state_obj.get("last_updated") if state_obj else None,
                }
            )
            by_domain[domain] = by_domain.get(domain, 0) + 1

        entity_rows.sort(
            key=lambda row: (
                (row.get("area_name") or "").casefold(),
                (row.get("device_name") or "").casefold(),
                (row.get("name") or "").casefold(),
                row.get("entity_id") or "",
            )
        )

        device_rows: list[dict[str, Any]] = []
        for device_id, device in device_by_id.items():
            area_id = device.get("area_id")
            area = area_by_id.get(area_id) if area_id else None
            floor_id = area.get("floor_id") if area else None
            floor = floor_by_id.get(floor_id) if floor_id else None
            entity_ids = sorted(devices_with_entities.get(device_id, set()))
            device_rows.append(
                {
                    "id": device_id,
                    "name": device.get("name_by_user") or device.get("name") or device_id,
                    "name_by_user": device.get("name_by_user"),
                    "manufacturer": device.get("manufacturer"),
                    "model": device.get("model"),
                    "model_id": device.get("model_id"),
                    "sw_version": device.get("sw_version"),
                    "hw_version": device.get("hw_version"),
                    "area_id": area_id,
                    "area_name": area.get("name") if area else None,
                    "floor_id": floor_id,
                    "floor_name": floor.get("name") if floor else None,
                    "config_entry_id": device.get("config_entry_id"),
                    "parent_device_id": device.get("parent_device_id"),
                    "integrations": sorted(device_integrations.get(device_id, set())),
                    "entity_ids": entity_ids,
                    "entity_count": len(entity_ids),
                }
            )
        device_rows.sort(
            key=lambda row: (
                (row.get("area_name") or "").casefold(),
                (row.get("name") or "").casefold(),
                row.get("id") or "",
            )
        )

        area_rows: list[dict[str, Any]] = []
        seen_areas: set[str] = set()
        for area_id, area in area_by_id.items():
            seen_areas.add(area_id)
            floor_id = area.get("floor_id")
            floor = floor_by_id.get(floor_id) if floor_id else None
            area_rows.append(
                {
                    "id": area_id,
                    "name": area.get("name") or area_id,
                    "floor_id": floor_id,
                    "floor_name": floor.get("name") if floor else None,
                    "icon": area.get("icon"),
                    "aliases": area.get("aliases") or [],
                    "entity_count": area_entity_count.get(area_id, 0),
                    "device_count": len(area_device_ids.get(area_id, set())),
                }
            )
        # An entity/device may point at an area the registry no longer returns.
        for area_id in sorted(area_entity_count):
            if area_id in seen_areas:
                continue
            area_rows.append(
                {
                    "id": area_id,
                    "name": area_id,
                    "floor_id": None,
                    "floor_name": None,
                    "icon": None,
                    "aliases": [],
                    "entity_count": area_entity_count.get(area_id, 0),
                    "device_count": len(area_device_ids.get(area_id, set())),
                }
            )
        area_rows.sort(key=lambda row: (row.get("name") or "").casefold())

        floor_rows = [
            {
                "id": floor_id,
                "name": floor.get("name") or floor_id,
                "level": floor.get("level"),
                "icon": floor.get("icon"),
                "aliases": floor.get("aliases") or [],
            }
            for floor_id, floor in floor_by_id.items()
        ]
        floor_rows.sort(key=lambda row: (row.get("level") is None, row.get("level") or 0, (row.get("name") or "").casefold()))

        warnings: list[str] = []
        if registry_error:
            warnings.append("registry_unavailable")

        return {
            "status": "ok",
            "addon_version": ADDON_VERSION,
            "generated_at": utc_now(),
            "elapsed_ms": round((time.monotonic() - started) * 1000, 1),
            "control_enabled": self.options.allow_control,
            "home_assistant": {
                "version": config.get("version"),
                "location_name": config.get("location_name"),
                "time_zone": config.get("time_zone"),
                "unit_system": config.get("unit_system"),
                "language": config.get("language"),
            },
            "counts": {
                "areas": len(area_rows),
                "floors": len(floor_rows),
                "devices": len(device_rows),
                "entities": len(entity_rows),
                "states": len(states),
                "domains": len(by_domain),
                "by_domain": dict(sorted(by_domain.items())),
            },
            "warnings": warnings,
            "floors": floor_rows,
            "areas": area_rows,
            "devices": device_rows,
            "entities": entity_rows,
        }

    # ---- services -------------------------------------------------------------

    def services(self, force: bool = False) -> list[dict[str, Any]]:
        now = time.monotonic()
        with self._lock:
            if self._services is not None and not force and now - self._services_at < 60.0:
                return self._services
        try:
            raw = self.client.get_services()
        except HAError:
            with self._lock:
                if self._services is not None:
                    return self._services
            raise
        filtered: list[dict[str, Any]] = []
        for entry in raw:
            domain = entry.get("domain")
            if not isinstance(domain, str) or not domain:
                continue
            if self.options.allowed_domains and domain not in self.options.allowed_domains:
                continue
            filtered.append(entry)
        with self._lock:
            self._services = filtered
            self._services_at = time.monotonic()
        return filtered

    def domain_allowed(self, domain: str) -> bool:
        return not self.options.allowed_domains or domain in self.options.allowed_domains

    def service_exists(self, domain: str, service: str) -> bool:
        for entry in self.services():
            if entry.get("domain") != domain:
                continue
            definitions = entry.get("services")
            return isinstance(definitions, dict) and service in definitions
        return False


# Stable display order for semantic capabilities (unknown names sort first;
# capability ordering is a presentation hint only).
_CAPABILITY_ORDER = {
    name: index
    for index, name in enumerate(
        [
            "toggle",
            "turn_on",
            "turn_off",
            "activate",
            "press",
            "trigger",
            "open",
            "close",
            "stop",
            "lock",
            "unlock",
            "play",
            "pause",
            "play_pause",
            "previous",
            "next",
            "set_brightness",
            "set_color_temp",
            "set_color",
            "set_effect",
            "set_position",
            "set_tilt_position",
            "open_tilt",
            "close_tilt",
            "stop_tilt",
            "set_temperature",
            "set_hvac_mode",
            "set_fan_mode",
            "set_preset_mode",
            "set_swing_mode",
            "set_humidity",
            "set_mode",
            "set_operation_mode",
            "set_percentage",
            "set_fan_speed",
            "oscillate",
            "set_direction",
            "set_volume",
            "mute",
            "select_source",
            "select_option",
            "set_value",
            "start",
            "return_home",
            "locate",
            "arm_home",
            "arm_away",
            "disarm",
            "set_away_mode",
        ]
    )
}
