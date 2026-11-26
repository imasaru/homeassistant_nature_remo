from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory  # type: ignore[attr-defined]
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import NatureRemoCoordinator
from .const import DOMAIN
from .entity import NatureRemoCoordinatorEntity, async_setup_dynamic_entities

PARALLEL_UPDATES = 0  # read-only, data comes from the coordinator


SENSOR_TYPES: dict[str, dict[str, Any]] = {
    "te": {
        "name": "Temperature",
        "translation_key": "temperature",
        "unit": "°C",
        "device_class": "temperature",
        "state_class": "measurement",
    },
    "hu": {
        "name": "Humidity",
        "translation_key": "humidity",
        "unit": "%",
        "device_class": "humidity",
        "state_class": "measurement",
    },
    "il": {
        "name": "Illuminance",
        "translation_key": "illuminance",
        "unit": None,  # 単位は指定しない
        "device_class": "illuminance",
        "state_class": "measurement",
    },
    "buy_power": {
        "name": "Buy Power",
        "translation_key": "buy_power",
        "unit": "kWh",
        "device_class": "energy",
        "state_class": "total_increasing",
    },
    "sold_power": {
        "name": "Sold Power",
        "translation_key": "sold_power",
        "unit": "kWh",
        "device_class": "energy",
        "state_class": "total_increasing",
    },
    "current_power": {
        "name": "Current Power",
        "translation_key": "current_power",
        "unit": "W",
        "device_class": "power",
        "state_class": "measurement",
    },
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """
    インテグレーション初期化時に呼ばれるセットアップ関数
    Nature Remoから取得した情報を元にセンサーエンティティを追加する

    Called when the integration is initialized.
    Adds sensor entities based on information retrieved from Nature Remo.
    """
    coordinator: NatureRemoCoordinator = entry.runtime_data.coordinator
    known: set[str] = set()

    def _add_new() -> None:
        new: list[SensorEntity | BinarySensorEntity] = []
        for appliance_id, data in coordinator.smart_meters.items():
            for key, desc in SENSOR_TYPES.items():
                if key not in data:
                    continue
                uid = f"nature_remo_sensor_{appliance_id}_{key}"
                if uid in known:
                    continue
                known.add(uid)
                new.append(
                    NatureRemoSensor(
                        coordinator,
                        appliance_id,
                        data["name"],
                        data["device"],
                        key,
                        desc,
                    )
                )
        for device_id, data in coordinator.devices.items():
            for key in ("te", "hu", "il"):
                if key not in data["events"]:
                    continue
                uid = f"nature_remo_sensor_{device_id}_{key}"
                if uid in known:
                    continue
                known.add(uid)
                new.append(
                    NatureRemoSensor(
                        coordinator,
                        device_id,
                        data["name"],
                        {
                            "device_id": data["device_id"],
                            "name": data["name"],
                            "firmware_version": data["firmware_version"],
                        },
                        key,
                        SENSOR_TYPES[key],
                    )
                )
        for device_id, data in coordinator.motion_sensors.items():
            device = {
                "device_id": data["device_id"],
                "name": data["name"],
                "firmware_version": data["firmware_version"],
            }
            if f"{device_id}_motion" not in known:
                known.add(f"{device_id}_motion")
                new.append(
                    NatureRemoMotionBinarySensor(
                        coordinator, device_id, data["name"], device
                    )
                )
            if f"{device_id}_last_motion" not in known:
                known.add(f"{device_id}_last_motion")
                new.append(
                    NatureRemoMotionTimeSensor(
                        coordinator, device_id, data["name"], device
                    )
                )
        if new:
            async_add_entities(new)

    async_setup_dynamic_entities(entry, coordinator, _add_new)


class NatureRemoSensor(NatureRemoCoordinatorEntity, SensorEntity):
    def __init__(
        self,
        coordinator: NatureRemoCoordinator,
        appliance_id: str,
        name: str,
        device: dict[str, Any],
        key: str,
        description: dict[str, Any],
    ) -> None:
        """
        センサークラスの初期化
        Initialize a base sensor entity for Nature Remo.
        """
        super().__init__(coordinator)
        self._attr_unique_id = f"nature_remo_sensor_{appliance_id}_{key}"
        self._attr_name = description["name"]
        self._attr_translation_key = description["translation_key"]
        self._device = device
        self._appliance_id = appliance_id
        self._attr_native_unit_of_measurement = description["unit"]
        self._attr_device_class = description["device_class"]
        self._attr_state_class = description["state_class"]
        self._key = key

    @property
    def native_value(self) -> Any:
        """
        センサーの現在値を返却する
        Return the current value of the sensor.
        """
        if self._key in ("te", "hu", "il"):
            device = self.coordinator.devices.get(self._appliance_id) or {}
            event = (device.get("events") or {}).get(self._key) or {}
            return event.get("val")

        meter = self.coordinator.smart_meters.get(self._appliance_id) or {}
        return meter.get(self._key)

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """
        センサーに追加の属性（Attributes）を付与する
        照度センサー（il）の場合、Nature Remoが返す0〜200の相対的な明るさスケールを補足情報として返す。

        Adds extra attributes to the sensor.
        For illuminance sensors ("il"), it returns supplemental info about Nature Remo's relative brightness scale (0–200).
        """
        attributes: dict[str, str] = {}

        if self._key == "il":
            attributes["raw_sensor_scale"] = "0-200"
            attributes["note"] = "This is a relative scale used by Nature Remo."

        return attributes


class NatureRemoMotionTimeSensor(NatureRemoCoordinatorEntity, SensorEntity):
    def __init__(
        self,
        coordinator: NatureRemoCoordinator,
        device_id: str,
        name: str,
        device: dict[str, Any],
    ) -> None:
        """
        モーション検出時刻センサーの初期化
        Initialize the motion detection timestamp sensor.
        """
        super().__init__(coordinator)
        self._device_id = device_id
        self._device = device
        self._attr_unique_id = f"{device_id}_last_motion"
        self._attr_name = "Last Motion"
        self._attr_translation_key = "last_motion"
        self._attr_device_class = SensorDeviceClass.TIMESTAMP
        self._attr_native_unit_of_measurement = None
        self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_entity_registry_enabled_default = False

    @property
    def native_value(self) -> datetime | None:
        """Return the last motion detection timestamp."""
        motion = self.coordinator.motion_sensors.get(self._device_id)
        last = motion.get("last_motion") if motion else None
        if isinstance(last, datetime):
            return last
        return None


class NatureRemoMotionBinarySensor(
    NatureRemoCoordinatorEntity, BinarySensorEntity
):
    def __init__(
        self,
        coordinator: NatureRemoCoordinator,
        device_id: str,
        name: str,
        device: dict[str, Any],
    ) -> None:
        """
        モーション検出センサーの初期化
        Initialize the binary motion sensor entity.
        """
        super().__init__(coordinator)
        self._device = device
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_motion"
        self._attr_name = "Motion"
        self._attr_translation_key = "motion"
        self._attr_device_class = BinarySensorDeviceClass.MOTION

    @property
    def is_on(self) -> bool:
        """
        最後にモーション検出してから5分以内の場合は「ON」を返す
        Return True if motion was detected within the last 5 minutes.
        """
        motion = self.coordinator.motion_sensors.get(self._device_id)
        last = motion.get("last_motion") if motion else None
        if isinstance(last, datetime):
            now = datetime.now(timezone.utc)
            return (now - last) < timedelta(minutes=5)
        return False
