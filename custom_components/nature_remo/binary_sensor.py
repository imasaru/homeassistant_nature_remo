"""Binary sensor platform for Nature Remo motion detection."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import NatureRemoCoordinator
from .entity import NatureRemoCoordinatorEntity, async_setup_dynamic_entities

PARALLEL_UPDATES = 0  # read-only, data comes from the coordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up binary sensor entities for motion detection."""
    coordinator: NatureRemoCoordinator = entry.runtime_data.coordinator
    known: set[str] = set()

    def _add_new() -> None:
        new: list[BinarySensorEntity] = []
        for device_id, data in coordinator.motion_sensors.items():
            if f"{device_id}_motion" not in known:
                known.add(f"{device_id}_motion")
                device = {
                    "device_id": data["device_id"],
                    "name": data["name"],
                    "firmware_version": data["firmware_version"],
                }
                new.append(
                    NatureRemoMotionBinarySensor(
                        coordinator, device_id, data["name"], device
                    )
                )
        if new:
            async_add_entities(new)

    async_setup_dynamic_entities(entry, coordinator, _add_new)


class NatureRemoMotionBinarySensor(
    NatureRemoCoordinatorEntity, BinarySensorEntity
):
    """Motion detection binary sensor for Nature Remo."""

    def __init__(
        self,
        coordinator: NatureRemoCoordinator,
        device_id: str,
        name: str,
        device: dict[str, Any],
    ) -> None:
        """Initialize the binary motion sensor entity."""
        super().__init__(coordinator)
        self._device = device
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_motion"
        self._attr_name = "Motion"
        self._attr_translation_key = "motion"
        self._attr_device_class = BinarySensorDeviceClass.MOTION

    @property
    def is_on(self) -> bool:
        """Return True if motion was detected within the last 5 minutes."""
        motion = self.coordinator.motion_sensors.get(self._device_id)
        last = motion.get("last_motion") if motion else None
        if isinstance(last, datetime):
            now = datetime.now(UTC)
            return (now - last) < timedelta(minutes=5)
        return False
