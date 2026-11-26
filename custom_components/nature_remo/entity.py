"""Shared base for Nature Remo entities.

This covers the quality-scale common-modules rule (a shared entity.py).
Entities use `_attr_has_entity_name = True` so Home Assistant builds the
friendly name as "{device} {entity}". Unique ids are unchanged, so entity
ids already in the registry (including bottom_reeme_*) stay the same.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity import DeviceInfo  # type: ignore[attr-defined]
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import NatureRemoCoordinator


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

