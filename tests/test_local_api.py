"""Unit tests for the Nature Remo local (LAN) API client."""

from __future__ import annotations

from typing import Any

import aiohttp
import pytest

from custom_components.nature_remo.local_api import (
    LOCAL_HEADERS,
    NatureRemoLocalAPI,
    NatureRemoLocalError,
    _url,
)


class FakeResponse:
    def __init__(
        self,
        status: int,
        json_data: Any = None,
        text: str = "",
        json_error: Exception | None = None,
    ) -> None:
        self.status = status
        self._json = json_data
        self._text = text
        self._json_error = json_error

    async def json(self, content_type: str | None = None) -> Any:
        if self._json_error:
            raise self._json_error
        return self._json

    async def text(self) -> str:
        return self._text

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


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("198.51.100.50", "http://198.51.100.50/messages"),
        (" 198.51.100.50 ", "http://198.51.100.50/messages"),
        ("http://198.51.100.50", "http://198.51.100.50/messages"),
        ("http://198.51.100.50/", "http://198.51.100.50/messages"),
        ("https://remo.local/", "https://remo.local/messages"),
    ],
)
def test_url_variants(host: str, expected: str) -> None:
    assert _url(host) == expected


async def test_send_signal_success() -> None:
    session = FakeSession(FakeResponse(200))
    api = NatureRemoLocalAPI(session, "198.51.100.50")  # type: ignore[arg-type]
    signal = {"format": "us", "freq": 38, "data": [1, 2, 3]}
    await api.send_signal(signal)
    method, url, kwargs = session.calls[0]
    assert method == "POST"
    assert url == "http://198.51.100.50/messages"
    assert kwargs["json"] == signal
    assert kwargs["headers"] == LOCAL_HEADERS


async def test_send_signal_http_error() -> None:
    session = FakeSession(FakeResponse(500, text="oops"))
    api = NatureRemoLocalAPI(session, "198.51.100.50")  # type: ignore[arg-type]
    with pytest.raises(NatureRemoLocalError, match="HTTP 500"):
        await api.send_signal({"data": []})


async def test_send_signal_network_error() -> None:
    session = FakeSession(aiohttp.ClientError("down"))
    api = NatureRemoLocalAPI(session, "198.51.100.50")  # type: ignore[arg-type]
    with pytest.raises(NatureRemoLocalError, match="ClientError"):
        await api.send_signal({"data": []})


async def test_send_signal_timeout() -> None:
    session = FakeSession(TimeoutError())
    api = NatureRemoLocalAPI(session, "http://host")  # type: ignore[arg-type]
    with pytest.raises(NatureRemoLocalError, match="TimeoutError"):
        await api.send_signal({"data": []})


async def test_get_last_signal_success() -> None:
    payload = {"format": "us", "freq": 38, "data": [9]}
    session = FakeSession(FakeResponse(200, json_data=payload))
    api = NatureRemoLocalAPI(session, "198.51.100.50")  # type: ignore[arg-type]
    assert await api.get_last_signal() == payload
    method, url, kwargs = session.calls[0]
    assert method == "GET"
    assert url == "http://198.51.100.50/messages"
    assert kwargs["headers"] == LOCAL_HEADERS


async def test_get_last_signal_empty() -> None:
    # 204 means "no signal" even if a body is present; do not parse it.
    session = FakeSession(FakeResponse(204, json_data={"format": "us", "data": [1]}))
    api = NatureRemoLocalAPI(session, "198.51.100.50")  # type: ignore[arg-type]
    assert await api.get_last_signal() is None


async def test_get_last_signal_non_dict() -> None:
    session = FakeSession(FakeResponse(200, json_data=["x"]))
    api = NatureRemoLocalAPI(session, "198.51.100.50")  # type: ignore[arg-type]
    assert await api.get_last_signal() is None


async def test_get_last_signal_http_error() -> None:
    session = FakeSession(FakeResponse(500, text="bad"))
    api = NatureRemoLocalAPI(session, "198.51.100.50")  # type: ignore[arg-type]
    with pytest.raises(NatureRemoLocalError, match="HTTP 500"):
        await api.get_last_signal()


async def test_get_last_signal_network_error() -> None:
    session = FakeSession(aiohttp.ClientError("down"))
    api = NatureRemoLocalAPI(session, "198.51.100.50")  # type: ignore[arg-type]
    with pytest.raises(NatureRemoLocalError, match="ClientError"):
        await api.get_last_signal()


async def test_get_last_signal_invalid_json() -> None:
    session = FakeSession(FakeResponse(200, json_error=ValueError("bad json")))
    api = NatureRemoLocalAPI(session, "198.51.100.50")  # type: ignore[arg-type]
    with pytest.raises(NatureRemoLocalError, match="ValueError"):
        await api.get_last_signal()
