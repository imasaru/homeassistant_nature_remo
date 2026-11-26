"""Unit tests for the Nature Remo cloud API client (no live network)."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from custom_components.nature_remo.api import (
    NATURE_REMO_URL,
    NatureRemoAPI,
    NatureRemoAuthError,
    NatureRemoConnectionError,
    NatureRemoRateLimitError,
    async_get_user,
)


class FakeResponse:
    """Minimal aiohttp-style response used as an async context manager."""

    def __init__(
        self,
        status: int,
        json_data: Any = None,
        text: str = "",
        headers: dict[str, str] | None = None,
        json_error: Exception | None = None,
    ) -> None:
        self.status = status
        self.headers = headers or {}
        self._json = json_data
        self._text = text
        self._json_error = json_error
        self.raise_for_status = MagicMock()

    async def json(self, content_type: str | None = None) -> Any:
        if self._json_error:
            raise self._json_error
        return self._json

    async def text(self) -> str:
        if self._text:
            return self._text
        return "" if self._json is None else str(self._json)

    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


class FakeSession:
    def __init__(self, response: FakeResponse | Exception) -> None:
        self._response = response
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def _record(self, method: str, url: str, kwargs: dict[str, Any]) -> FakeResponse:
        self.calls.append((method, url, kwargs))
        if isinstance(self._response, Exception):
            raise self._response
        return self._response

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        return self._record("GET", url, kwargs)

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        return self._record("POST", url, kwargs)


def _ok(json_data: Any = None, headers: dict[str, str] | None = None) -> FakeResponse:
    return FakeResponse(200, json_data=json_data if json_data is not None else {}, headers=headers)


async def test_uses_injected_session() -> None:
    marker = object()
    api = NatureRemoAPI("tok", marker)  # type: ignore[arg-type]
    async with api._session() as session:
        assert session is marker


async def test_temporary_session_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[MagicMock] = []

    class _Temp:
        def __init__(self) -> None:
            created.append(self)
            self.closed = False

        async def __aenter__(self) -> "_Temp":
            return self

        async def __aexit__(self, *args: object) -> None:
            self.closed = True

    monkeypatch.setattr("custom_components.nature_remo.api.aiohttp.ClientSession", _Temp)
    api = NatureRemoAPI("tok")
    async with api._session() as session:
        assert session is created[0]
    assert created[0].closed is True


async def test_get_success_and_rate_limit_headers() -> None:
    session = FakeSession(
        _ok(
            [{"id": "ac1"}],
            headers={
                "X-Rate-Limit-Limit": "30",
                "X-Rate-Limit-Remaining": "28",
                "X-Rate-Limit-Reset": "1731500000",
            },
        )
    )
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    assert await api.get_appliances() == [{"id": "ac1"}]
    method, url, kwargs = session.calls[0]
    assert method == "GET"
    assert url == f"{NATURE_REMO_URL}/appliances"
    assert kwargs["headers"]["Authorization"] == "Bearer tok"


async def test_get_devices() -> None:
    session = FakeSession(_ok([{"id": "dev1"}]))
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    assert await api.get_devices() == [{"id": "dev1"}]
    assert session.calls[0][1].endswith("/devices")


@pytest.mark.parametrize(
    ("status", "exc"),
    [
        (429, NatureRemoRateLimitError),
        (401, NatureRemoAuthError),
        (403, NatureRemoAuthError),
        (500, NatureRemoConnectionError),
        (404, NatureRemoConnectionError),
    ],
)
async def test_get_raises_typed_errors(status: int, exc: type[Exception]) -> None:
    session = FakeSession(FakeResponse(status, text="nope"))
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    with pytest.raises(exc):
        await api.get_appliances()


async def test_get_network_error() -> None:
    session = FakeSession(aiohttp.ClientError("boom"))
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    with pytest.raises(NatureRemoConnectionError, match="boom"):
        await api.get_devices()


async def test_get_rate_limit_header_without_reset() -> None:
    session = FakeSession(
        _ok([], headers={"X-Rate-Limit-Limit": "30", "X-Rate-Limit-Remaining": "1"})
    )
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    assert await api.get_appliances() == []


async def test_get_invalid_rate_reset_header() -> None:
    session = FakeSession(_ok([], headers={"X-Rate-Limit-Reset": "not-a-number"}))
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    assert await api.get_appliances() == []


async def test_send_command_climate_success() -> None:
    session = FakeSession(_ok({"mode": "cool", "temp": "24"}))
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    result = await api.send_command_climate({"operation_mode": "cool"}, "ac1")
    assert result == {"mode": "cool", "temp": "24"}
    method, url, kwargs = session.calls[0]
    assert method == "POST"
    assert url.endswith("/appliances/ac1/aircon_settings")
    assert kwargs["data"] == {"operation_mode": "cool"}


async def test_send_command_climate_http_error() -> None:
    session = FakeSession(FakeResponse(500, text="fail", headers={"X-Rate-Limit-Reset": "1"}))
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    with pytest.raises(NatureRemoConnectionError):
        await api.send_command_climate({"button": "power-off"}, "ac1")


async def test_send_command_climate_network_error() -> None:
    session = FakeSession(aiohttp.ClientError("down"))
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    with pytest.raises(NatureRemoConnectionError):
        await api.send_command_climate({}, "ac1")


async def test_send_light_command_success() -> None:
    session = FakeSession(_ok({"status": "ok"}))
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    assert await api.send_light_command("li1", "night") == {"status": "ok"}
    method, url, kwargs = session.calls[0]
    assert url.endswith("/appliances/li1/light")
    assert kwargs["data"] == {"button": "night"}


async def test_send_light_command_http_error() -> None:
    session = FakeSession(FakeResponse(429, text="slow down"))
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    with pytest.raises(NatureRemoRateLimitError):
        await api.send_light_command("li1", "on")


async def test_send_light_command_network_error() -> None:
    session = FakeSession(TimeoutError("t"))
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    with pytest.raises(NatureRemoConnectionError):
        await api.send_light_command("li1", "on")


async def test_send_command_signal_success() -> None:
    session = FakeSession(_ok())
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    await api.send_command_signal("sig-1")
    assert session.calls[0][1].endswith("/signals/sig-1/send")


async def test_send_command_signal_http_error() -> None:
    session = FakeSession(FakeResponse(404, text="missing"))
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    with pytest.raises(NatureRemoConnectionError):
        await api.send_command_signal("sig-1")


async def test_send_command_signal_network_error() -> None:
    session = FakeSession(aiohttp.ClientConnectionError("x"))
    api = NatureRemoAPI("tok", session)  # type: ignore[arg-type]
    with pytest.raises(NatureRemoConnectionError):
        await api.send_command_signal("sig-1")


async def test_async_get_user_success() -> None:
    session = FakeSession(_ok({"id": "user-123"}))
    assert await async_get_user(session, "tok") == {"id": "user-123"}  # type: ignore[arg-type]
    method, url, kwargs = session.calls[0]
    assert method == "GET"
    assert url == f"{NATURE_REMO_URL}/users/me"
    assert kwargs["headers"]["Authorization"] == "Bearer tok"


@pytest.mark.parametrize("status", [401, 403])
async def test_async_get_user_auth(status: int) -> None:
    session = FakeSession(FakeResponse(status))
    with pytest.raises(NatureRemoAuthError):
        await async_get_user(session, "tok")  # type: ignore[arg-type]


async def test_async_get_user_http_error() -> None:
    session = FakeSession(FakeResponse(503))
    with pytest.raises(NatureRemoConnectionError, match="HTTP 503"):
        await async_get_user(session, "tok")  # type: ignore[arg-type]


async def test_async_get_user_network_error() -> None:
    session = FakeSession(aiohttp.ClientError("no route"))
    with pytest.raises(NatureRemoConnectionError, match="no route"):
        await async_get_user(session, "tok")  # type: ignore[arg-type]


async def test_async_get_user_unexpected_payload() -> None:
    session = FakeSession(_ok(["not", "a", "dict"]))
    with pytest.raises(NatureRemoConnectionError, match="unexpected"):
        await async_get_user(session, "tok")  # type: ignore[arg-type]


def test_parse_smart_meter_unit_table_and_bad_values() -> None:
    api = NatureRemoAPI("tok")
    # unit 0x0A = 10, coefficient 2, buy 3 -> 60
    parsed = api.parse_smart_meter_properties(
        [
            {"epc": "211", "val": "2"},
            {"epc": "225", "val": "10"},
            {"epc": "224", "val": "3"},
            {"epc": "227", "val": "not-int"},
            {"epc": "231", "val": "9"},
            {"epc": "215", "val": "8"},
        ]
    )
    assert parsed["buy_power"] == 60
    assert parsed["sold_power"] == 0
    assert parsed["instant_power"] == 9

    # unknown unit falls back to 1; missing list is zeros
    empty = api.parse_smart_meter_properties([])
    assert empty == {"buy_power": 0, "sold_power": 0, "instant_power": 0}


def test_parse_smart_meter_milli_unit_scale() -> None:
    """EPC 225 value 0x03 means 0.001 kWh per raw count."""
    api = NatureRemoAPI("tok")
    parsed = api.parse_smart_meter_properties(
        [
            {"epc": "211", "val": "1"},
            {"epc": "225", "val": "3"},
            {"epc": "224", "val": "5000"},
            {"epc": "227", "val": "2000"},
        ]
    )
    assert parsed["buy_power"] == pytest.approx(5.0)
    assert parsed["sold_power"] == pytest.approx(2.0)
