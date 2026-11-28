"""HTTP-boundary fake for Nature Remo cloud and local APIs.

Scenario tests patch only ``async_get_clientsession`` and speak to this
session. They do not stub NatureRemoAPI methods or entity internals.
"""

from __future__ import annotations

import copy
import json
from typing import Any
from unittest.mock import patch

import aiohttp

NATURE_REMO_URL = "https://api.nature.global/1"

DEVICE_LIVING = {
    "id": "dev1",
    "name": "Living",
    "firmware_version": "Remo/1.0.0",
    "newest_events": {
        "te": {"val": 22.5},
        "hu": {"val": 40},
        "il": {"val": 12},
        "mo": {"created_at": "2026-11-12T15:00:00Z"},
    },
}

RANGE_MODES = {
    "cool": {
        "temp": ["18", "19", "20", "21", "22", "23", "24", "25", "26"],
        "vol": ["auto", "1", "2", "3"],
        "dir": ["auto", "still", "swing"],
    },
    "warm": {"temp": ["16", "18", "20", "22"], "vol": ["auto"], "dir": ["auto"]},
    "dry": {"temp": ["20"], "vol": [], "dir": []},
    "blow": {"temp": [""], "vol": ["auto"], "dir": ["auto"]},
    "auto": {"temp": ["25"], "vol": ["auto"], "dir": ["auto"]},
}


def appliance(
    appliance_id: str,
    typ: str,
    name: str,
    *,
    signals: list[dict[str, str]] | None = None,
    settings: dict[str, Any] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": appliance_id,
        "type": typ,
        "nickname": name,
        "device": {
            "id": "dev1",
            "name": "Living",
            "firmware_version": "Remo/1.0.0",
        },
        "signals": signals or [],
    }
    if typ == "AC":
        data["settings"] = settings or {
            "mode": "cool",
            "button": "",
            "temp": "24.0",
            "vol": "auto",
            "dir": "still",
        }
        data["aircon"] = {"range": {"modes": RANGE_MODES}}
    data.update(extra)
    return data


DEVICE_BEDROOM = {
    "id": "dev2",
    "name": "Bedroom",
    "firmware_version": "Remo/1.0.0",
    "newest_events": {"te": {"val": 20.0}},
}


DEFAULT_APPLIANCES = [
    appliance("ac1", "AC", "Living AC", signals=[{"name": "on", "id": "s-on"}]),
    appliance("li1", "LIGHT", "Ceiling", signals=[{"name": "off", "id": "s-off"}]),
    appliance("ir1", "IR", "TV", signals=[{"name": "on", "id": "s1"}]),
    appliance(
        "sm1",
        "EL_SMART_METER",
        "Meter",
        smart_meter={
            "echonetlite_properties": [
                {"epc": "211", "val": "1"},
                {"epc": "227", "val": "2"},
                {"epc": "231", "val": "300"},
            ]
        },
    ),
]


class FakeResponse:
    """Minimal aiohttp response used as an async context manager."""

    def __init__(
        self,
        status: int,
        body: Any = None,
        headers: dict[str, str] | None = None,
        text: str | None = None,
    ) -> None:
        self.status = status
        self._body = body
        self._text = text
        self.headers = headers or {}

    async def json(self, content_type: str | None = None) -> Any:
        if self._body is None:
            raise ValueError("no JSON body")
        return self._body

    async def text(self) -> str:
        if self._text is not None:
            return self._text
        if self._body is not None:
            return json.dumps(self._body)
        return ""

    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, *args: object) -> bool:
        return False


class NatureHTTP:
    """Recorded Nature cloud + local HTTP surface for scenario tests."""

    def __init__(self) -> None:
        self.user: dict[str, Any] = {"id": "user-123", "nickname": "Home"}
        self.devices: list[dict[str, Any]] = [copy.deepcopy(DEVICE_LIVING)]
        self.appliances: list[dict[str, Any]] = copy.deepcopy(DEFAULT_APPLIANCES)
        self.posts: list[tuple[str, Any, Any]] = []
        self.post_headers: list[tuple[str, dict[str, str]]] = []
        self.get_headers: list[tuple[str, dict[str, str]]] = []
        self.cloud_get_status: int = 200
        self.cloud_post_status: int = 200
        self.local_post_status: int = 200
        self.local_get_body: dict[str, Any] | None = None
        self.cloud_down: bool = False
        self.rate_limit_headers: dict[str, str] = {
            "X-Rate-Limit-Limit": "30",
            "X-Rate-Limit-Remaining": "0",
            "X-Rate-Limit-Reset": "1732600000",
        }

    def dispatch(self, method: str, url: str, data: Any = None, body: Any = None) -> FakeResponse:
        if self.cloud_down and "api.nature.global" in url:
            raise aiohttp.ClientConnectionError("cloud down")
        if method == "GET" and url.endswith("/users/me"):
            return FakeResponse(self.cloud_get_status, self.user, self._headers())
        if method == "GET" and url.endswith("/devices"):
            return FakeResponse(self.cloud_get_status, self.devices, self._headers())
        if method == "GET" and url.endswith("/appliances"):
            return FakeResponse(self.cloud_get_status, self.appliances, self._headers())
        if method == "POST" and "/aircon_settings" in url:
            payload = data if isinstance(data, dict) else {}
            settings = {
                "mode": payload.get("operation_mode", "cool"),
                "button": payload.get("button", ""),
                "temp": payload.get("temperature", "24"),
                "vol": payload.get("air_volume", "auto"),
                "dir": payload.get("air_direction", "still"),
            }
            return FakeResponse(self.cloud_post_status, settings, self._headers())
        if method == "POST" and url.endswith("/light"):
            return FakeResponse(self.cloud_post_status, {"button": "on"}, self._headers())
        if method == "POST" and "/signals/" in url and url.rstrip("/").endswith("/send"):
            return FakeResponse(self.cloud_post_status, {}, self._headers())
        if method == "POST" and url.rstrip("/").endswith("/messages"):
            if self.local_post_status // 100 != 2:
                return FakeResponse(self.local_post_status, text="local failed")
            return FakeResponse(self.local_post_status, {})
        if method == "GET" and url.rstrip("/").endswith("/messages"):
            if self.local_get_body is None:
                return FakeResponse(204)
            return FakeResponse(200, self.local_get_body)
        return FakeResponse(404, text=f"unmocked {method} {url}")

    def _headers(self) -> dict[str, str]:
        if self.cloud_get_status == 429 or self.cloud_post_status == 429:
            return dict(self.rate_limit_headers)
        return {}

    def session(self) -> FakeSession:
        return FakeSession(self)


class FakeSession:
    """Stand-in for Home Assistant's shared aiohttp ClientSession."""

    def __init__(self, http: NatureHTTP) -> None:
        self._http = http
        self.closed = False

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        self._http.get_headers.append((str(url), dict(kwargs.get("headers") or {})))
        return self._http.dispatch("GET", str(url))

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        self._http.posts.append((str(url), kwargs.get("data"), kwargs.get("json")))
        headers = kwargs.get("headers") or {}
        self._http.post_headers.append((str(url), dict(headers)))
        return self._http.dispatch(
            "POST", str(url), data=kwargs.get("data"), body=kwargs.get("json")
        )

    async def close(self) -> None:
        self.closed = True


SESSION_PATCH_TARGETS = (
    "custom_components.nature_remo.async_get_clientsession",
    "custom_components.nature_remo.config_flow.async_get_clientsession",
    "custom_components.nature_remo.climate.async_get_clientsession",
)


def patch_clientsession(http: NatureHTTP) -> patch:
    """Patch every integration import of async_get_clientsession."""
    session = http.session()

    def _get_session(*_args: Any, **_kwargs: Any) -> FakeSession:
        return session

    # Nested patches: return an ExitStack-like combined context via patch.multiple? 
    # Caller should use install_session().
    raise RuntimeError("use install_session()")


# The fake the *next* ``async_get_clientsession`` call returns. ``install_session``
# sets it and leaves it set: a config-entry reload kicked off inside the block
# (options update listener, ``async_update_entry``) runs after the block has
# exited and must still reach the fake, never a real aiohttp session / DNS.
_current: NatureHTTP | None = None


def _current_session(*_args: Any, **_kwargs: Any) -> FakeSession:
    global _current
    if _current is None:
        _current = NatureHTTP()
        _current.cloud_down = True  # nothing was installed: behave as offline
    return _current.session()


def reset_session() -> None:
    global _current
    _current = None


def patch_clientsession_for_test():
    """Patch every integration import for the whole test (see conftest)."""
    from contextlib import ExitStack

    reset_session()
    stack = ExitStack()
    for target in SESSION_PATCH_TARGETS:
        stack.enter_context(patch(target, _current_session))
    return stack


def install_session(http: NatureHTTP):
    """Context manager that fakes the HTTP session at the integration boundary.

    ``http`` stays the active fake until the test ends (or another
    ``install_session`` replaces it), even after the ``with`` block exits.
    """
    from contextlib import ExitStack

    global _current
    _current = http
    session = http.session()

    def _get_session(*_args: Any, **_kwargs: Any) -> FakeSession:
        return session

    stack = ExitStack()
    for target in SESSION_PATCH_TARGETS:
        stack.enter_context(patch(target, _get_session))
    return stack
