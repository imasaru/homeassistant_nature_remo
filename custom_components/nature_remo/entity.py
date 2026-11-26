"""Shared base for Nature Remo entities.

This covers the quality-scale common-modules rule (a shared entity.py) without
changing friendly names or entity ids. `_attr_has_entity_name` is intentionally
not set: that would change the names shown in the UI and needs a deliberate OK.
"""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.entity import DeviceInfo  # type: ignore[attr-defined]
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import NatureRemoCoordinator


class NatureRemoBaseEntity:
    """Shared device_info for entities attached to a Remo device."""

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
    CoordinatorEntity[NatureRemoCoordinator], NatureRemoBaseEntity
):
    """Coordinator-backed entity that becomes unavailable when the cloud poll fails."""

