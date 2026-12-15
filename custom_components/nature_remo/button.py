"""Extra AC commands for locally controlled Fujitsu AR-RFF2J air conditioners.

One button per command that Nature Remo's built-in appliance does not offer but
the west room Xiao ESPHome controller does (high power, fan only, mild dry, swing
horizontal / both). The buttons send through the appliance's climate entity,
which owns the current mode, temperature, fan and swing; nothing here changes the
climate entity's own commands.
"""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    LOCAL_PROTOCOL_FUJITSU_ARRFF2J,
    LOCAL_PROTOCOL_NONE,
    OPT_LOCAL_PROTOCOL,
)
from .entity import NatureRemoBaseEntity, async_setup_dynamic_entities
from .ir.extras import EXTRAS

_LOGGER = logging.getLogger(__name__)
PARALLEL_UPDATES = 1  # one IR send at a time


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data.coordinator
    known: set[str] = set()

    def _add_new() -> None:
        new: list[ButtonEntity] = []
        for appliance in coordinator.aircons.values():
            aid = appliance["appliance_id"]
            if aid in known:
                continue
            proto = entry.options.get(
                OPT_LOCAL_PROTOCOL.format(appliance_id=aid), LOCAL_PROTOCOL_NONE
            )
            if proto != LOCAL_PROTOCOL_FUJITSU_ARRFF2J:
                continue
            known.add(aid)
            new.extend(NatureRemoExtraButton(appliance, key) for key in EXTRAS)
        if new:
            async_add_entities(new)

    async_setup_dynamic_entities(entry, coordinator, _add_new)


class NatureRemoExtraButton(NatureRemoBaseEntity, ButtonEntity):
    _attr_should_poll = False

    def __init__(self, appliance: dict[str, Any], key: str) -> None:
        self._key = key
        self._appliance_id = appliance["appliance_id"]
        self._attr_unique_id = f"nature_remo_extra_{key}_{self._appliance_id}"
        self._attr_translation_key = key
        device = appliance.get("device") or {}
        self._device = {
            "device_id": device.get("device_id"),
            "name": device.get("name"),
            "firmware_version": device.get("firmware_version", ""),
        }

    async def async_press(self) -> None:
        climate_id = er.async_get(self.hass).async_get_entity_id(
            "climate", DOMAIN, f"nature_remo_climate_{self._appliance_id}"
        )
        component = self.hass.data.get("climate")
        entity = component.get_entity(climate_id) if component and climate_id else None
        if entity is None:
            raise HomeAssistantError("The air conditioner entity for this button is not loaded.")
        await entity.async_send_extra(self._key)
