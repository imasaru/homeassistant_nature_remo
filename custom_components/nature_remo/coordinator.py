from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from aiohttp import ClientError
from homeassistant.components.light import LightEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    NatureRemoAPI,
    NatureRemoAuthError,
    NatureRemoConnectionError,
    NatureRemoRateLimitError,
)
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


class NatureRemoCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """
    Nature Remo API からデータを取得するコーディネーター.
    Coordinator to fetch data from the Nature Remo API.
    """

    def __init__(self, hass: HomeAssistant, api: NatureRemoAPI, update_interval: int = 60) -> None:
        """初期化."""
        super().__init__(
            hass,
            _LOGGER,
            name="Nature Remo Coordinator",
            update_interval=timedelta(seconds=update_interval),
        )
        self.api = api
        self.devices: dict[str, dict[str, Any]] = {}
        self.aircons: dict[str, dict[str, Any]] = {}
        self.lights: dict[str, dict[str, Any]] = {}
        self.ir_remotes: dict[str, dict[str, Any]] = {}
        self.smart_meters: dict[str, dict[str, Any]] = {}
        self.motion_sensors: dict[str, dict[str, Any]] = {}
        self.entity_map: dict[str, LightEntity] = {}
        self._rate_limit_hits = 0
        self._configured_interval = timedelta(seconds=update_interval)

    async def _async_update_data(self) -> dict[str, Any]:
        """APIを1回だけ呼び、各アプライアンスの情報を取得."""
        _LOGGER.info("NatureRemoCoordinator.async_update_data start.")
        try:
            # Fetch both first so a failed poll keeps the last good caches.
            devices = await self.api.get_devices() or []
            appliances = await self.api.get_appliances() or []

            # Remoデバイス本体（温湿度センサーなど）の処理
            self.devices = {}
            for device in devices:
                device_id = device.get("id")
                name = device.get("name", "Unnamed")
                newest_events = device.get("newest_events", {})

                # モーションセンサー辞書の追加
                motion_event = newest_events.get("mo")
                if motion_event:
                    created_at_str = motion_event.get("created_at")
                    if created_at_str:
                        # UTCのISO8601文字列をdatetime型に変換して保存しておく
                        created_at = datetime.fromisoformat(
                            created_at_str.replace("Z", "+00:00")
                        )
                        self.motion_sensors[device_id] = {
                            "name": name,
                            "device_id": device_id,
                            "last_motion": created_at,
                            "firmware_version": device.get("firmware_version", ""),
                        }

                # 温湿度センサー辞書の追加
                self.devices[device_id] = {
                    "name": name,
                    "device_id": device_id,
                    "events": newest_events,
                    "firmware_version": device.get("firmware_version", ""),
                }

            # 初期化
            self.aircons = {}
            self.lights = {}
            self.smart_meters = {}
            self.ir_remotes = {}

            for appliance in appliances:
                appliance_type = appliance.get("type")
                appliance_id = appliance.get("id")
                nickname = appliance.get("nickname", "Unnamed")
                # The cloud can omit the hub block or send it as null.
                hub = appliance.get("device") or {}
                device_info = {
                    "name": hub.get("name", "No Name"),
                    "device_id": hub.get("id", ""),
                    "firmware_version": hub.get("firmware_version", ""),
                }
                appliance_info = {
                    "name": nickname,
                    "appliance_id": appliance_id,
                    "device": device_info,
                }

                # スマートメーターの処理
                if appliance_type == "EL_SMART_METER":
                    properties = appliance.get("smart_meter", {}).get(
                        "echonetlite_properties", []
                    )
                    parsed = self.api.parse_smart_meter_properties(properties)

                    _LOGGER.debug(
                        f"[{nickname}]buy_power:{parsed["buy_power"]}, sold_power:{parsed["sold_power"]}, current_power:{parsed["instant_power"]}"
                    )
                    self.smart_meters[appliance_id] = {
                        "name": nickname,
                        "appliance_id": appliance_id,
                        "device": device_info,
                        "buy_power": parsed["buy_power"],
                        "sold_power": parsed["sold_power"],
                        "current_power": parsed["instant_power"],
                    }

                # エアコン（AC）の処理
                elif appliance_type == "AC":
                    self.aircons[appliance_id] = appliance_info
                    # signalsにボタンが設定されていればリモートエンティティに追加
                    signals = appliance.get("signals", [])
                    if signals:
                        self.ir_remotes[appliance_id] = {
                            "name": nickname,
                            "appliance_id": appliance_id,
                            "device": device_info,
                            "signals": signals,
                        }

                # 照明（LIGHT）の処理
                elif appliance_type == "LIGHT":
                    self.lights[appliance_id] = appliance_info
                    # signalsにボタンが設定されていればリモートエンティティに追加
                    signals = appliance.get("signals", [])
                    if signals:
                        self.ir_remotes[appliance_id] = {
                            "name": nickname,
                            "appliance_id": appliance_id,
                            "device": device_info,
                            "signals": signals,
                        }

                # IRの処理
                elif appliance_type == "IR":
                    signals = appliance.get("signals", [])
                    if signals:
                        self.ir_remotes[appliance_id] = {
                            "name": nickname,
                            "appliance_id": appliance_id,
                            "device": device_info,
                            "signals": signals,
                        }

            self._clear_rate_limit_issue()
            self.update_interval = self._configured_interval
            return {ac["id"]: ac for ac in appliances}
        except NatureRemoAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except NatureRemoRateLimitError as err:
            self._note_rate_limit()
            if err.reset_time is not None:
                wait = max(
                    (err.reset_time - datetime.now(UTC)).total_seconds(), 0
                )
                cap = 15 * 60  # max 15 min
                self.update_interval = timedelta(seconds=min(wait, cap))
                _LOGGER.info(
                    "Rate-limited: retry after %.0fs (cap %ds)",
                    self.update_interval.total_seconds(),
                    cap,
                )
            raise UpdateFailed(f"クラウドのレート制限: {err}") from err
        except (NatureRemoConnectionError, ClientError) as err:
            raise UpdateFailed(f"通信エラー: {err}") from err  # ネットワーク系のエラー
        except TimeoutError as err:
            raise UpdateFailed("APIの応答がタイムアウトしました") from err
        except ValueError as err:
            raise UpdateFailed(f"JSONデータのパースエラー: {err}") from err

    def _note_rate_limit(self) -> None:
        """Create a repair issue after repeated HTTP 429 responses."""
        self._rate_limit_hits += 1
        if self._rate_limit_hits < 3:
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            "rate_limit",
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="rate_limit",
        )

    def _clear_rate_limit_issue(self) -> None:
        """Drop the rate-limit repair issue after a successful poll."""
        if self._rate_limit_hits:
            ir.async_delete_issue(self.hass, DOMAIN, "rate_limit")
        self._rate_limit_hits = 0
