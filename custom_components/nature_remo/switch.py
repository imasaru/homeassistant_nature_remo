"""Oshirase (お知らせ) toggle for locally controlled Fujitsu AR-RFF2J air conditioners.

One restored switch per climate appliance whose local protocol is AR-RFF2J. The
switch only stores the preference; the climate entity reads it when it builds the
next local IR frame (footer bit 0x40). Cloud sends are unaffected (Nature's
prebuilt signals always have oshirase OFF). Default: OFF.
"""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import EntityCategory  # type: ignore[attr-defined]
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import (
    DOMAIN,
    LOCAL_PROTOCOL_FUJITSU_ARRFF2J,
    LOCAL_PROTOCOL_NONE,
    OPT_LOCAL_PROTOCOL,
)
from .entity import NatureRemoBaseEntity, async_setup_dynamic_entities

_LOGGER = logging.getLogger(__name__)
PARALLEL_UPDATES = 0  # local toggle, no device I/O


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data.coordinator
    store = entry.runtime_data.oshirase
    known: set[str] = set()

    def _add_new() -> None:
        new = []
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
            new.append(OshiraseSwitch(store, appliance))
        if new:
            async_add_entities(new)

    async_setup_dynamic_entities(entry, coordinator, _add_new)


class OshiraseSwitch(NatureRemoBaseEntity, SwitchEntity, RestoreEntity):
    _attr_icon = "mdi:bell-ring-outline"
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "oshirase"

    def __init__(self, store: dict[str, bool], appliance: dict[str, Any]) -> None:
        self._store = store
        self._appliance_id = appliance["appliance_id"]
        self._attr_unique_id = f"nature_remo_oshirase_{self._appliance_id}"
        # Friendly name comes from has_entity_name + translation_key "oshirase".
        # Unique id is unchanged so existing entity ids stay in the registry.
        self._store.setdefault(self._appliance_id, False)
        device = appliance.get("device") or {}
        self._device = {
            "device_id": device.get("device_id"),
            "name": device.get("name"),
            "firmware_version": device.get("firmware_version", ""),
        }
        self._device_id = device.get("device_id")

    @property
    def is_on(self) -> bool:
        return bool(self._store.get(self._appliance_id, False))

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        self._store[self._appliance_id] = last is not None and last.state == STATE_ON
        self.async_write_ha_state()

    def _async_write_climate_state(self) -> None:
        """Refresh the sibling climate entity so its oshirase attribute updates."""
        hass = self.hass
        if getattr(hass, "data", None) is None:
            return
        climate_id = er.async_get(hass).async_get_entity_id(
            "climate", DOMAIN, f"nature_remo_climate_{self._appliance_id}"
        )
        if not climate_id:
            return
        component = hass.data.get("climate")
        entity = component.get_entity(climate_id) if component is not None else None
        if entity is not None:
            entity.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._store[self._appliance_id] = True
        self.async_write_ha_state()
        self._async_write_climate_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._store[self._appliance_id] = False
        self.async_write_ha_state()
        self._async_write_climate_state()
