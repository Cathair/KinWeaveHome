"""Configuration and API-token handling for the KinWeave HA bridge.

The add-on is configured through Home Assistant's standard
``/data/options.json``.  A small number of runtime paths/ports can be
overridden through environment variables so the same code can be exercised
against a fake Supervisor in tests.
"""

from __future__ import annotations

import json
import os
import re
import secrets
from dataclasses import dataclass
from typing import Any

ADDON_NAME = "KinWeave Home Assistant Bridge"
ADDON_VERSION = "0.1.0"

DEFAULT_OPTIONS_FILE = "/data/options.json"
DEFAULT_DATA_DIR = "/data"
DEFAULT_API_BASE = "http://supervisor/core/api"
DEFAULT_WS_URL = "ws://supervisor/core/websocket"
DEFAULT_API_PORT = 8098
DEFAULT_INGRESS_PORT = 8099
DEFAULT_BIND_ADDR = "0.0.0.0"


@dataclass(frozen=True)
class Options:
    """Resolved add-on configuration.

    ``api_token`` is intentionally resolved once at startup.  It is either the
    value configured by the user, the KINWEAVE_API_TOKEN test override, or a
    random token persisted under the add-on's private ``/data`` directory.
    """

    title: str
    allow_control: bool
    allowed_domains: frozenset[str]
    refresh_seconds: int
    event_buffer_size: int
    state_cache_seconds: float
    options_file: str
    data_dir: str
    api_port: int
    ingress_port: int
    bind_addr: str
    api_base: str
    ws_url: str
    api_token: str
    token_source: str


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    if value is None:
        return default
    value = value.strip()
    return value or default


def _int_env(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(_env(name, str(default)))
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


def _float_env(name: str, default: float, minimum: float, maximum: float) -> float:
    try:
        value = float(_env(name, str(default)))
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


def _parse_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    raw = str(value).strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off", ""}:
        return False
    return default


def _parse_domains(value: Any) -> frozenset[str]:
    """Accept a comma/space separated string (the schema type is ``str``)."""
    if value is None:
        return frozenset()
    if isinstance(value, (list, tuple, set, frozenset)):
        parts = [str(item) for item in value]
    else:
        parts = re.split(r"[,\s]+", str(value))
    normalized = {part.strip().lower() for part in parts if part.strip()}
    # "*" or "all" is a convenient wildcard for "no domain restriction".
    if "*" in normalized or "all" in normalized:
        return frozenset()
    return frozenset(normalized)


def _read_json_file(path: str) -> dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        print(f"[WARN] Could not read {path}: {exc}", flush=True)
        return {}
    return data if isinstance(data, dict) else {}


def _write_token(path: str, token: str) -> None:
    """Write a token to a 0600 file using a same-directory rename."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(token + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass


def resolve_api_token(configured: str, data_dir: str) -> tuple[str, str]:
    """Return ``(token, source)``.

    Priority: explicit add-on option, test environment override, persisted
    generated token.  The generated token is kept in ``<data_dir>/api_token`` so
    it survives add-on restarts and can be copied by the operator.
    """
    configured = (configured or "").strip()
    if configured:
        return configured, "options"

    env_token = os.environ.get("KINWEAVE_API_TOKEN", "").strip()
    if env_token:
        return env_token, "environment"

    path = os.path.join(data_dir, "api_token")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            existing = handle.read().strip()
        if existing:
            return existing, "generated"
    except FileNotFoundError:
        pass
    except OSError as exc:
        print(f"[WARN] Could not read token file {path}: {exc}", flush=True)

    token = secrets.token_urlsafe(32)
    _write_token(path, token)
    return token, "generated"


def load_options() -> Options:
    """Read options.json and environment overrides.

    Options only change when the user saves the add-on configuration and the
    Supervisor restarts the container, so reading them once at startup is
    sufficient (matching Home Assistant's documented behaviour).
    """
    options_file = _env("KINWEAVE_OPTIONS_FILE", DEFAULT_OPTIONS_FILE)
    raw = _read_json_file(options_file)

    title = str(raw.get("title") or "KinWeave Home").strip() or "KinWeave Home"
    allow_control = _parse_bool(raw.get("allow_control"), True)
    allowed_domains = _parse_domains(raw.get("allowed_domains"))

    try:
        refresh_seconds = int(raw.get("refresh_seconds", 30))
    except (TypeError, ValueError):
        refresh_seconds = 30
    refresh_seconds = max(5, min(300, refresh_seconds))

    try:
        event_buffer_size = int(raw.get("event_buffer_size", 200))
    except (TypeError, ValueError):
        event_buffer_size = 200
    event_buffer_size = max(20, min(1000, event_buffer_size))

    data_dir = _env("KINWEAVE_DATA_DIR", DEFAULT_DATA_DIR)
    token, token_source = resolve_api_token(str(raw.get("api_token") or ""), data_dir)

    return Options(
        title=title,
        allow_control=allow_control,
        allowed_domains=allowed_domains,
        refresh_seconds=refresh_seconds,
        event_buffer_size=event_buffer_size,
        state_cache_seconds=_float_env("KINWEAVE_STATE_CACHE_SECONDS", 2.0, 0.0, 300.0),
        options_file=options_file,
        data_dir=data_dir,
        api_port=_int_env("KINWEAVE_API_PORT", DEFAULT_API_PORT, 1, 65535),
        ingress_port=_int_env("KINWEAVE_INGRESS_PORT", DEFAULT_INGRESS_PORT, 1, 65535),
        bind_addr=_env("KINWEAVE_BIND_ADDR", DEFAULT_BIND_ADDR),
        api_base=_env("KINWEAVE_HA_API_BASE", DEFAULT_API_BASE).rstrip("/"),
        ws_url=_env("KINWEAVE_HA_WS_URL", DEFAULT_WS_URL),
        api_token=token,
        token_source=token_source,
    )


def utc_now() -> str:
    """UTC timestamp with millisecond precision and a trailing Z."""
    from datetime import datetime, timezone

    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )
