"""Shared base for Nature Remo entities.

This covers the quality-scale common-modules rule (a shared entity.py).
Entities use `_attr_has_entity_name = True` so Home Assistant builds the
friendly name as "{device} {entity}". Appliance nicknames that already
start with the Remo device name have that prefix stripped so the UI does
not show "Living Living AC". Unique ids are unchanged, so entity ids
already in the registry (including bottom_reeme_*) stay the same.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity import DeviceInfo  # type: ignore[attr-defined]
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import NatureRemoCoordinator



def entity_name_without_device_prefix(
    device_name: str | None, entity_name: str | None
) -> str | None:
    """Return an entity name that will not repeat the device name in the UI.

    With has_entity_name, Home Assistant shows "{device} {entity}". If the
    Nature appliance is already called "Living AC" on a device named "Living",
    stripping the leading device prefix leaves "AC" and the friendly name is
    "Living AC". When the names are the same, return None so the entity uses
    only the device name (the device's main feature).
    """
    name = (entity_name or "").strip()
    device = (device_name or "").strip()
    if not name:
        return None
    if not device:
        return name
    if name.lower() == device.lower():
        return None
    prefix = device + " "
    if name.lower().startswith(prefix.lower()):
        stripped = name[len(device) :].strip()
        return stripped or None
    return name


def async_setup_dynamic_entities(
    entry: ConfigEntry,
    coordinator: NatureRemoCoordinator,
    add_entities: Callable[[], None],
) -> None:
    """Add entities now and again after each coordinator refresh."""
    add_entities()
    entry.async_on_unload(coordinator.async_add_listener(add_entities))


class NatureRemoBaseEntity:
    """Shared device_info and entity-name policy for Remo-attached entities."""

    _attr_has_entity_name = True
    _device: dict[str, Any]

    @property
    def device_info(self) -> DeviceInfo | None:
        """Return the Remo device this entity belongs to."""
        device_id = self._device.get("device_id")
        if not device_id:
            return None
        return {
            "identifiers": {(DOMAIN, device_id)},
            "name": self._device.get("name"),
            "manufacturer": "Nature",
            "model": self._device.get("firmware_version") or "Nature Remo",
        }


class NatureRemoCoordinatorEntity(
    NatureRemoBaseEntity, CoordinatorEntity[NatureRemoCoordinator]
):
    """Coordinator-backed entity that becomes unavailable when the cloud poll fails."""

