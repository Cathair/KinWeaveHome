"""Optional realtime Home Assistant state event buffer.

The API is intentionally small: clients poll ``/api/v1/events?since=<seq>``.
Keeping the subscription in the add-on means KinWeave clients do not need to
know Home Assistant's WebSocket authentication protocol and can catch up after
a temporary disconnect from the bounded in-memory ring.
"""

from __future__ import annotations

import socket
import threading
from collections import deque
from typing import Any

from .config import utc_now
from .ha_client import HAWebSocket


def normalize_state_changed(message: dict[str, Any]) -> dict[str, Any] | None:
    """Convert a HA ``state_changed`` event into the bridge's compact shape."""
    if message.get("type") != "event":
        return None
    event = message.get("event")
    if not isinstance(event, dict) or event.get("event_type") != "state_changed":
        return None
    data = event.get("data")
    if not isinstance(data, dict):
        return None
    entity_id = data.get("entity_id")
    if not isinstance(entity_id, str) or "." not in entity_id:
        return None
    old_state_obj = data.get("old_state") if isinstance(data.get("old_state"), dict) else None
    new_state_obj = data.get("new_state") if isinstance(data.get("new_state"), dict) else None
    reference = new_state_obj or old_state_obj or {}
    attrs = reference.get("attributes")
    if not isinstance(attrs, dict):
        attrs = {}
    old_attrs = (old_state_obj or {}).get("attributes")
    if not isinstance(old_attrs, dict):
        old_attrs = {}

    old_value = old_state_obj.get("state") if old_state_obj else None
    new_value = new_state_obj.get("state") if new_state_obj else None
    domain = entity_id.split(".", 1)[0]
    return {
        "event_type": "state_changed",
        "time_fired": event.get("time_fired") or utc_now(),
        "entity_id": entity_id,
        "domain": domain,
        "name": attrs.get("friendly_name") or (old_attrs.get("friendly_name") if not new_state_obj else None),
        "old_state": old_value,
        "new_state": new_value,
        "state_changed": old_value != new_value,
        "attributes": attrs,
        "attributes_changed": bool(old_state_obj and new_state_obj and old_attrs != attrs),
        "last_changed": new_state_obj.get("last_changed") if new_state_obj else None,
        "last_updated": new_state_obj.get("last_updated") if new_state_obj else None,
        "context_id": (event.get("context") or {}).get("id")
        if isinstance(event.get("context"), dict)
        else None,
    }


class StateEventMonitor:
    """Maintains one HA WebSocket subscription and a bounded event ring."""

    def __init__(
        self,
        ws_url: str,
        token: str,
        capacity: int = 200,
        allowed_domains: frozenset[str] | None = None,
    ):
        self.ws_url = ws_url
        self.token = token
        self.capacity = max(20, min(1000, capacity))
        self.allowed_domains = allowed_domains or frozenset()
        self._events: deque[dict[str, Any]] = deque(maxlen=self.capacity)
        self._seq = 0
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._active_ws: HAWebSocket | None = None
        self._status: dict[str, Any] = {
            "connected": False,
            "subscribed": False,
            "started_at": None,
            "connected_at": None,
            "last_event_at": None,
            "last_error": None,
            "reconnects": 0,
            "received": 0,
            "recorded": 0,
        }

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="kinweave-ha-event-monitor", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            ws = self._active_ws
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass

    def _run(self) -> None:
        with self._lock:
            self._status["started_at"] = utc_now()
        backoff = 1.0
        while not self._stop.is_set():
            ws: HAWebSocket | None = None
            try:
                ws = HAWebSocket(self.ws_url, self.token, timeout=15.0)
                ws.connect()
                with self._lock:
                    self._active_ws = ws
                if ws.sock is not None:
                    ws.sock.settimeout(45.0)
                subscription_id = ws.subscribe("state_changed")
                with self._lock:
                    self._status.update(
                        {
                            "connected": True,
                            "subscribed": True,
                            "connected_at": utc_now(),
                            "last_error": None,
                        }
                    )
                backoff = 1.0
                print(
                    "[INFO] HA event monitor connected; "
                    f"state_changed subscription id={subscription_id}",
                    flush=True,
                )
                while not self._stop.is_set():
                    try:
                        message = ws.recv_json()
                    except socket.timeout:
                        ws.ping()
                        continue
                    if message.get("type") != "event" or message.get("id") != subscription_id:
                        continue
                    with self._lock:
                        self._status["received"] = int(self._status["received"]) + 1
                    row = normalize_state_changed(message)
                    if row is None:
                        continue
                    if self.allowed_domains and row["domain"] not in self.allowed_domains:
                        continue
                    self._record(row)
            except Exception as exc:
                with self._lock:
                    self._status.update(
                        {
                            "connected": False,
                            "subscribed": False,
                            "last_error": str(exc),
                            "reconnects": int(self._status["reconnects"]) + 1,
                        }
                    )
                if not self._stop.is_set():
                    print(f"[WARN] HA event monitor disconnected: {exc}", flush=True)
                    self._stop.wait(backoff)
                    backoff = min(30.0, backoff * 2.0)
            finally:
                with self._lock:
                    self._active_ws = None
                if ws is not None:
                    ws.close()

    def _record(self, row: dict[str, Any]) -> None:
        with self._lock:
            self._seq += 1
            stored = dict(row)
            stored["seq"] = self._seq
            self._events.append(stored)
            self._status["recorded"] = int(self._status["recorded"]) + 1
            self._status["last_event_at"] = stored.get("time_fired") or utc_now()
            self._status["latest_seq"] = self._seq

    def status(self) -> dict[str, Any]:
        with self._lock:
            status = dict(self._status)
            status["capacity"] = self.capacity
            status["buffered"] = len(self._events)
            status["oldest_seq"] = self._events[0]["seq"] if self._events else 0
            status["latest_seq"] = self._events[-1]["seq"] if self._events else 0
            if self.allowed_domains:
                status["filter_domains"] = sorted(self.allowed_domains)
            else:
                status["filter_domains"] = ["*"]
            return status

    def query(
        self,
        since: int = 0,
        limit: int = 200,
        entity_id: str = "",
        domain: str = "",
    ) -> dict[str, Any]:
        limit = max(1, min(self.capacity, limit, 1000))
        with self._lock:
            history = list(self._events)
            oldest = history[0]["seq"] if history else 0
            latest = history[-1]["seq"] if history else 0
            rows = [row for row in history if int(row.get("seq", 0)) > since]
            if entity_id:
                rows = [row for row in rows if row.get("entity_id") == entity_id]
            if domain:
                rows = [row for row in rows if row.get("domain") == domain]
            rows = rows[-limit:]
            status = self.status()
        return {
            "status": "ok",
            "oldest_seq": oldest,
            "latest_seq": latest,
            "gap": bool(since and oldest and since < oldest - 1),
            "events": rows,
            "monitor": status,
        }
