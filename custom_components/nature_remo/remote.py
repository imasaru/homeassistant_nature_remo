from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any

from homeassistant.components.remote import RemoteEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import NatureRemoAPI, NatureRemoAuthError, NatureRemoConnectionError
from .const import DOMAIN
from .coordinator import NatureRemoCoordinator
from .entity import (
    NatureRemoCoordinatorEntity,
    async_setup_dynamic_entities,
    entity_name_without_device_prefix,
)

_LOGGER = logging.getLogger(__name__)
PARALLEL_UPDATES = 1  # one cloud command at a time per platform

ON_COMMANDS = ["on", "オン"]
OFF_COMMANDS = ["off", "オフ"]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Nature Remoのリモートエンティティを初期化する. / Set up remote entities for Nature Remo (IR Remotes)."""
    coordinator: NatureRemoCoordinator = entry.runtime_data.coordinator
    api: NatureRemoAPI = entry.runtime_data.api
    known: set[str] = set()

    def _add_new() -> None:
        new = [
            NatureRemoRemoteEntity(
                coordinator=coordinator, api=api, remote_info=remote_info
            )
            for remote_info in coordinator.ir_remotes.values()
            if remote_info["appliance_id"] not in known
        ]
        for entity in new:
            known.add(entity._appliance_id)
        if new:
            async_add_entities(new)

    async_setup_dynamic_entities(entry, coordinator, _add_new)


class NatureRemoRemoteEntity(NatureRemoCoordinatorEntity, RemoteEntity):
    """
    Nature Remo の赤外線リモコンを表すRemoteEntityクラス.
    Representation of a Nature Remo IR Remote as a RemoteEntity.
    """

    def __init__(
        self,
        coordinator: NatureRemoCoordinator,
        api: NatureRemoAPI,
        remote_info: dict[str, Any],
    ) -> None:
        """リモートエンティティを初期化. / Initialize the remote entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"nature_remo_remote_{remote_info['appliance_id']}"
        self._attr_name = entity_name_without_device_prefix(
            (remote_info.get("device") or {}).get("name"), remote_info["name"]
        )
        self._coordinator = coordinator
        self._api = api
        self._device = remote_info["device"]
        self._appliance_id = remote_info["appliance_id"]
        self._remote_info = remote_info
        self._commands = {s["name"].lower(): s["id"] for s in remote_info["signals"]}

        self._last_command = "off"
        # コマンド候補を保存
        self._power_on_id = next(
            (self._commands[c] for c in ON_COMMANDS if c in self._commands), None
        )
        self._power_off_id = next(
            (self._commands[c] for c in OFF_COMMANDS if c in self._commands), None
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """このエンティティの追加属性を返却する. / Return extra attributes for this entity."""
        return {
            "available_commands": list(self._commands.keys()),
            "command": self._last_command,
        }

    @property
    def available(self) -> bool:
        """このエンティティが利用可能かどうかを返却する. / Return whether this entity is available."""
        return super().available and bool(self._commands)

    @property  # type: ignore[misc]
    def state(self) -> str | None:  # type: ignore[override]
        """現在の状態（最後に送信されたコマンド）を返却する. / Return the current state (last command sent)."""
        return self._last_command

    @property
    def _full_name(self) -> str:
        """Return the full remote name: device name + nickname, avoiding duplication."""
        device_name = str((self._remote_info.get("device") or {}).get("name") or "")
        nickname = str(self._remote_info.get("name") or "")
        if not device_name:
            return nickname
        if nickname.startswith(device_name + " "):
            return nickname
        if nickname.startswith(device_name):
            return nickname
        return f"{device_name} {nickname}"

    async def async_send_command(self, command: Iterable[str], **kwargs: Any) -> None:
        """指定されたコマンドをリモコンに送信します。 / Send a command to the remote."""
        if isinstance(command, str):
            command = [command]

        for cmd in command:
            normalized_cmd = cmd.lower()
            signal_id = self._commands.get(normalized_cmd)
            if not signal_id:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="unknown_command",
                    translation_placeholders={"command": str(cmd)},
                )

            try:
                await self.coordinator.api.send_command_signal(signal_id)
            except (NatureRemoAuthError, NatureRemoConnectionError) as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="cannot_connect"
                ) from err

            if normalized_cmd in ON_COMMANDS:
                self._last_command = "on"
            elif normalized_cmd in OFF_COMMANDS:
                self._last_command = "off"
            else:
                self._last_command = cmd
            self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """turn_on サービス呼び出し時の処理 / Handle the turn_on service call."""
        if self._power_on_id:
            try:
                await self.coordinator.api.send_command_signal(self._power_on_id)
            except (NatureRemoAuthError, NatureRemoConnectionError) as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="cannot_connect"
                ) from err
            self._last_command = "on"
            self.async_write_ha_state()
        else:
            _LOGGER.debug(f"Power ON command not available for {self.name}")
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="power_command_missing",
                translation_placeholders={
                    "command": "on",
                    "name": self._full_name,
                },
            )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """turn_off サービス呼び出し時の処理. / Handle the turn_off service call."""
        if self._power_off_id:
            try:
                await self.coordinator.api.send_command_signal(self._power_off_id)
            except (NatureRemoAuthError, NatureRemoConnectionError) as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="cannot_connect"
                ) from err
            self._last_command = "off"
            self.async_write_ha_state()
        else:
            _LOGGER.debug(f"Power OFF command not available for {self.name}")
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="power_command_missing",
                translation_placeholders={
                    "command": "off",
                    "name": self._full_name,
                },
            )
