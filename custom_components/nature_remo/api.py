import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)
NATURE_REMO_URL = "https://api.nature.global/1"


class NatureRemoAPI:
    """
    Nature RemoのAPIを管理するクラス.
    Class to handle Nature Remo API communication.
    """

    def __init__(
        self, token: str, session: aiohttp.ClientSession | None = None
    ) -> None:
        """
        Nature Remo APIの初期化.
        Initialize the Nature Remo API.

        Pass Home Assistant's shared session (async_get_clientsession) so no
        new connection pool is opened per request. Without one, a short-lived
        session is created per call as before.
        """
        self._token = token
        self._shared_session = session

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[aiohttp.ClientSession]:
        """Yield the shared session, or a temporary one if none was given."""
        if self._shared_session is not None:
            yield self._shared_session
            return
        async with aiohttp.ClientSession() as session:
            yield session

    def _log_rate_limit(self, response: aiohttp.ClientResponse) -> None:
        """Log X-Rate-Limit headers when the cloud includes them."""
        rate_limit = response.headers.get("X-Rate-Limit-Limit")
        rate_remaining = response.headers.get("X-Rate-Limit-Remaining")
        rate_reset = response.headers.get("X-Rate-Limit-Reset")
        reset_time: datetime | str | None = None
        if rate_reset is not None:
            try:
                reset_time = datetime.fromtimestamp(int(rate_reset))
            except (TypeError, ValueError):
                reset_time = rate_reset
        _LOGGER.debug(
            "NatureRemo RateLimit → Limit: %s, Remaining: %s, Reset: %s",
            rate_limit,
            rate_remaining,
            reset_time,
        )

    def _raise_for_status(
        self, status: int, context: str, headers: dict[str, str]
    ) -> None:
        """Raise a typed error for a non-success Nature Remo HTTP status."""
        if status == 429:
            _LOGGER.warning("API制限に達しました! 429 Too Many Requests.")
            reset_ts: datetime | None = None
            raw = headers.get("X-Rate-Limit-Reset")
            if raw is not None:
                try:
                    reset_ts = datetime.fromtimestamp(int(raw))
                except (TypeError, ValueError):
                    pass
            raise NatureRemoRateLimitError(
                f"HTTP 429 during {context}", reset_time=reset_ts
            )
        if status in (401, 403):
            raise NatureRemoAuthError(f"HTTP {status} during {context}")
        if status != 200:
            _LOGGER.error("Failed to fetch request: %s", status)
            raise NatureRemoConnectionError(f"HTTP {status} during {context}")

    async def _get(self, path: str) -> Any:
        """
        Nature RemoのAPI GETリクエスト用の内部メソッド.
        Internal method to perform GET requests to the Nature Remo API.
        """
        headers = {"Authorization": f"Bearer {self._token}"}
        url = f"{NATURE_REMO_URL}{path}"
        try:
            async with (
                self._session() as session,
                session.get(url, headers=headers) as response,
            ):
                self._log_rate_limit(response)
                self._raise_for_status(response.status, path, dict(response.headers))
                return await response.json()
        except (NatureRemoAuthError, NatureRemoConnectionError):
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise NatureRemoConnectionError(str(err)) from err

    async def get_appliances(self) -> Any:
        """
        Nature Remo API からすべての家電情報を取得.
        Fetch all appliance information from the Nature Remo API.
        """
        return await self._get("/appliances")

    async def get_devices(self) -> Any:
        """
        Nature Remoのデバイス一覧を取得（温湿度センサー含む）.
        Retrieve the list of devices from Nature Remo, including temperature and humidity sensors.
        """
        return await self._get("/devices")

    async def send_command_climate(self, payload: dict[str, Any], appliance_id: str) -> Any:
        """
        Nature Remo APIを使ってエアコンを操作.
        Control the air conditioner using the Nature Remo API.
        """
        _LOGGER.info("Setting payload: %s", payload)
        headers = {"Authorization": f"Bearer {self._token}"}
        api_url = f"{NATURE_REMO_URL}/appliances/{appliance_id}/aircon_settings"

        try:
            async with (
                self._session() as session,
                session.post(api_url, headers=headers, data=payload) as response,
            ):
                self._log_rate_limit(response)
                if response.status != 200:
                    error_text = await response.text()
                    _LOGGER.error("エアコンの操作に失敗しました: %s", error_text)
                    self._raise_for_status(response.status, "aircon_settings", dict(response.headers))
                response_json = await response.json()
                _LOGGER.info("エアコンの操作に成功しました: %s", response_json)
                return response_json
        except (NatureRemoAuthError, NatureRemoConnectionError):
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise NatureRemoConnectionError(str(err)) from err

    async def send_light_command(self, appliance_id: str, command: str) -> Any:
        """
        Nature Remo LightのON/OFFを送信.
        Send ON/OFF commands to Nature Remo Light.
        """
        _LOGGER.info(f"Send Light applicance_id:{appliance_id} command:{command}")
        url = f"{NATURE_REMO_URL}/appliances/{appliance_id}/light"

        headers = {"Authorization": f"Bearer {self._token}"}
        payload = {"button": command}

        try:
            async with (
                self._session() as session,
                session.post(url, headers=headers, data=payload) as response,
            ):
                self._log_rate_limit(response)
                if response.status != 200:
                    error_text = await response.text()
                    _LOGGER.error(
                        "Nature Remo API Error: %s - %s", response.status, error_text
                    )
                    self._raise_for_status(response.status, "light", dict(response.headers))
                response_json = await response.json()
                _LOGGER.info("照明の操作に成功しました： %s", response_json)
                return response_json
        except (NatureRemoAuthError, NatureRemoConnectionError):
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise NatureRemoConnectionError(str(err)) from err

    def parse_smart_meter_properties(
        self, properties: list[dict[str, Any]]
    ) -> dict[str, float]:
        """
        Nature Remo E / E Liteのechonetlite_propertiesを元に買電・売電・瞬時電力をパースして返却する.
        Parse echonetlite_properties from Nature Remo E / E Lite to extract buy/sell power and instantaneous power.
        """
        # 値が欠損している場合にも備え、各種初期値を定義
        coefficient = 1
        unit_power = 0
        buy_power_raw = 0
        sold_power_raw = 0
        instant_power = 0

        for prop in properties:
            epc = int(prop.get("epc") or 0)
            val_str = prop.get("val", "0")
            try:
                val = int(val_str)
            except ValueError:
                val = 0

            # epc（Echonet Lite Property）に応じて各値を格納
            if epc == 211:  # 係数
                coefficient = val
            elif epc == 215:  # 有効桁数（今回は使用せず）
                continue
            elif epc == 224:  # 積算買電量
                buy_power_raw = val
            elif epc == 225:  # 単位（指数）
                unit_power = val
            elif epc == 227:  # 積算売電量
                sold_power_raw = val
            elif epc == 231:  # 瞬時電力（W）
                instant_power = val

        # 単位変換テーブルを定義
        unit_table = {
            0x00: 1,
            0x01: 0.1,
            0x02: 0.01,
            0x03: 0.001,
            0x04: 0.0001,
            0x0A: 10,
            0x0B: 100,
            0x0C: 1000,
            0x0D: 10000,
        }

        # 取得した値を変換
        factor = coefficient * unit_table.get(unit_power, 1)
        buy_power = buy_power_raw * factor
        sold_power = sold_power_raw * factor

        # センサー用データとして返却
        return {
            "buy_power": buy_power,
            "sold_power": sold_power,
            "instant_power": instant_power,
        }

    async def send_command_signal(self, signal_id: str) -> None:
        """
        指定されたシグナルIDを使ってNature Remo APIを送信する.
        Send a signal by its ID using the Nature Remo API.
        """
        api_url = f"{NATURE_REMO_URL}/signals/{signal_id}/send"
        headers = {"Authorization": f"Bearer {self._token}"}

        try:
            async with self._session() as session:
                async with session.post(api_url, headers=headers) as response:
                    if response.status != 200:
                        body = await response.text()
                        _LOGGER.error("Failed to send signal %s: %s", signal_id, body)
                        self._raise_for_status(response.status, f"signals/{signal_id}", dict(response.headers))
        except (NatureRemoAuthError, NatureRemoConnectionError):
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise NatureRemoConnectionError(str(err)) from err


class NatureRemoAuthError(Exception):
    """The Nature Remo cloud rejected the access token."""


class NatureRemoConnectionError(Exception):
    """The Nature Remo cloud could not be reached."""


class NatureRemoRateLimitError(NatureRemoConnectionError):
    """The Nature Remo cloud rejected the request with HTTP 429.

    ``reset_time`` is the UTC datetime from the ``X-Rate-Limit-Reset``
    header (may be ``None`` when the header is absent).
    """

    def __init__(self, message: str, *, reset_time: datetime | None = None) -> None:
        super().__init__(message)
        self.reset_time = reset_time


async def async_get_user(session: aiohttp.ClientSession, token: str) -> dict[str, Any]:
    """Return the Nature account for ``token`` (GET /1/users/me).

    Used by the config flow and setup to test the token before anything else.
    Raises NatureRemoAuthError for a rejected token and NatureRemoConnectionError
    for network problems or unexpected replies.
    """
    headers = {"Authorization": f"Bearer {token}"}
    try:
        async with session.get(
            f"{NATURE_REMO_URL}/users/me",
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=15),
        ) as response:
            if response.status in (401, 403):
                raise NatureRemoAuthError
            if response.status != 200:
                raise NatureRemoConnectionError(f"HTTP {response.status}")
            data = await response.json()
    except (aiohttp.ClientError, TimeoutError) as err:
        raise NatureRemoConnectionError(str(err)) from err
    if not isinstance(data, dict):
        raise NatureRemoConnectionError("unexpected reply")
    return data
