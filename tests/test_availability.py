"""Cloud-down availability, stale-device removal, and related platform behaviour."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nature_remo import async_remove_config_entry_device
from custom_components.nature_remo.api import (
    NatureRemoAPI,
    NatureRemoAuthError,
    NatureRemoRateLimitError,
)
from custom_components.nature_remo.const import DOMAIN
from custom_components.nature_remo.coordinator import NatureRemoCoordinator
from custom_components.nature_remo.light import NatureRemoLight
from custom_components.nature_remo.remote import NatureRemoRemoteEntity
from custom_components.nature_remo.sensor import (
    NatureRemoMotionBinarySensor,
    NatureRemoMotionTimeSensor,
    NatureRemoSensor,
    SENSOR_TYPES,
)
from custom_components.nature_remo.switch import OshiraseSwitch

from .test_coordinator import APPLIANCES, DEVICE_LIVING, _mock_api
from .test_errors import SETUP_GET_USER, USER, _setup_entry


def _state_by_unique_id(hass: HomeAssistant, domain: str, unique_id: str):
    from homeassistant.helpers import entity_registry as er

    entity_id = er.async_get(hass).async_get_entity_id(domain, DOMAIN, unique_id)
    assert entity_id is not None, f"missing {domain} unique_id={unique_id}"
    state = hass.states.get(entity_id)
    assert state is not None, f"no state for {entity_id}"
    return entity_id, state


async def test_entities_unavailable_after_cloud_failure(hass: HomeAssistant) -> None:
    entry = await _setup_entry(hass)
    coordinator = entry.runtime_data.coordinator
    temp_id, temp = _state_by_unique_id(hass, "sensor", "nature_remo_sensor_dev1_te")
    light_id, light = _state_by_unique_id(hass, "light", "nature_remo_light_li1")
    climate_id, climate = _state_by_unique_id(hass, "climate", "nature_remo_climate_ac1")
    remote_id, remote = _state_by_unique_id(hass, "remote", "nature_remo_remote_ir1")
    assert temp.state not in ("unavailable", "unknown")
    assert light.state != "unavailable"
    assert climate.state != "unavailable"
    assert remote.state != "unavailable"

    from aiohttp import ClientError

    coordinator.api.get_devices = AsyncMock(side_effect=ClientError("down"))
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success is False
    assert hass.states.get(temp_id).state == "unavailable"
    assert hass.states.get(light_id).state == "unavailable"
    assert hass.states.get(climate_id).state == "unavailable"
    assert hass.states.get(remote_id).state == "unavailable"


async def test_light_available_property() -> None:
    coord = MagicMock()
    coord.last_update_success = True
    coord.data = {}
    coord.async_add_listener = MagicMock(return_value=lambda: None)
    entity = NatureRemoLight(
        coord,
        {"appliance_id": "li1", "name": "Ceiling", "device": {"device_id": "dev1", "name": "Living", "firmware_version": "x"}},
        {"device_id": "dev1", "name": "Living", "firmware_version": "x"},
        MagicMock(),
    )
    assert entity.available is True
    coord.last_update_success = False
    assert entity.available is False
    assert entity.device_info["manufacturer"] == "Nature"


async def test_light_command_errors() -> None:
    coord = MagicMock()
    coord.last_update_success = True
    coord.data = {}
    api = MagicMock()
    api.send_light_command = AsyncMock(side_effect=NatureRemoAuthError())
    entity = NatureRemoLight(
        coord,
        {"appliance_id": "li1", "name": "Ceiling", "device": {"device_id": "dev1", "name": "L"}},
        {"device_id": "dev1", "name": "L"},
        api,
    )
    entity.async_write_ha_state = MagicMock()  # type: ignore[method-assign]
    entity._supported_effects = ["on", "off"]
    with pytest.raises(HomeAssistantError):
        await entity.async_turn_on()
    with pytest.raises(HomeAssistantError):
        await entity.async_turn_on(remo_light_mode="disco")
    with pytest.raises(HomeAssistantError):
        await entity.async_turn_off()


async def test_light_turn_on_off_success() -> None:
    coord = MagicMock()
    coord.last_update_success = True
    coord.data = {
        "li1": {"light": {"state": {"power": "on", "last_button": "night"}, "buttons": [{"name": "on"}, {"name": "off"}, {"name": "night"}]}}
    }
    api = MagicMock()
    api.send_light_command = AsyncMock(return_value={"ok": True})
    entity = NatureRemoLight(
        coord,
        {"appliance_id": "li1", "name": "Ceiling", "device": {"device_id": "dev1", "name": "L"}},
        {"device_id": "dev1", "name": "L"},
        api,
    )
    entity.async_write_ha_state = MagicMock()  # type: ignore[method-assign]
    entity.update_status()
    assert entity.is_on is True
    assert entity.extra_state_attributes["mode"] == "night"
    await entity.async_turn_on()
    assert entity.is_on is True
    await entity.async_turn_off()
    assert entity.is_on is False


async def test_remote_command_errors() -> None:
    coord = MagicMock()
    coord.last_update_success = True
    coord.api = MagicMock()
    coord.api.send_command_signal = AsyncMock(side_effect=NatureRemoAuthError())
    entity = NatureRemoRemoteEntity(
        coord,
        coord.api,
        {
            "appliance_id": "ir1",
            "name": "TV",
            "device": {"device_id": "dev1", "name": "L"},
            "signals": [{"name": "on", "id": "s-on"}, {"name": "mute", "id": "s-mute"}],
        },
    )
    entity.async_write_ha_state = MagicMock()  # type: ignore[method-assign]
    assert entity.available is True
    coord.last_update_success = False
    assert entity.available is False
    coord.last_update_success = True
    with pytest.raises(HomeAssistantError):
        await entity.async_send_command(["nope"])
    with pytest.raises(HomeAssistantError):
        await entity.async_send_command(["on"])
    with pytest.raises(HomeAssistantError):
        await entity.async_turn_on()
    # no off signal
    entity_no_off = NatureRemoRemoteEntity(
        coord,
        coord.api,
        {
            "appliance_id": "ir2",
            "name": "Fan",
            "device": {"device_id": "dev1", "name": "L"},
            "signals": [{"name": "on", "id": "s-on"}],
        },
    )
    with pytest.raises(HomeAssistantError):
        await entity_no_off.async_turn_off()


async def test_remote_send_success() -> None:
    coord = MagicMock()
    coord.last_update_success = True
    coord.api = MagicMock()
    coord.api.send_command_signal = AsyncMock()
    entity = NatureRemoRemoteEntity(
        coord,
        coord.api,
        {
            "appliance_id": "ir1",
            "name": "TV",
            "device": {"device_id": "dev1", "name": "L"},
            "signals": [
                {"name": "on", "id": "s-on"},
                {"name": "off", "id": "s-off"},
                {"name": "mute", "id": "s-mute"},
            ],
        },
    )
    entity.async_write_ha_state = MagicMock()  # type: ignore[method-assign]
    await entity.async_send_command("mute")
    assert entity.state == "mute"
    await entity.async_turn_on()
    assert entity.state == "on"
    await entity.async_turn_off()
    assert entity.state == "off"
    assert "mute" in entity.extra_state_attributes["available_commands"]


def test_motion_timestamp_device_class() -> None:
    coord = MagicMock()
    coord.last_update_success = True
    when = datetime(2026, 11, 12, 15, 0, tzinfo=timezone.utc)
    coord.motion_sensors = {"dev1": {"last_motion": when}}
    entity = NatureRemoMotionTimeSensor(
        coord, "dev1", "Living", {"device_id": "dev1", "name": "Living", "firmware_version": "x"}
    )
    assert entity.device_class is SensorDeviceClass.TIMESTAMP
    assert entity.entity_category is EntityCategory.DIAGNOSTIC
    assert entity.native_value == when
    coord.motion_sensors = {}
    assert entity.native_value is None
    binary = NatureRemoMotionBinarySensor(
        coord, "dev1", "Living", {"device_id": "dev1", "name": "Living", "firmware_version": "x"}
    )
    assert binary.is_on is False
    coord.motion_sensors = {"dev1": {"last_motion": when}}
    # 2026-11-12 is in the past relative to "now", so is_on is False
    assert binary.is_on is False
    coord.motion_sensors = {"dev1": {"last_motion": datetime.now(timezone.utc)}}
    assert binary.is_on is True
    sensor = NatureRemoSensor(
        coord,
        "dev1",
        "Living",
        {"device_id": "dev1", "name": "Living", "firmware_version": "x"},
        "il",
        SENSOR_TYPES["il"],
    )
    coord.devices = {"dev1": {"events": {"il": {"val": 12}}}}
    assert sensor.native_value == 12
    assert sensor.extra_state_attributes["raw_sensor_scale"] == "0-200"
    energy = NatureRemoSensor(
        coord,
        "sm1",
        "Meter",
        {"device_id": "dev1", "name": "Living", "firmware_version": "x"},
        "buy_power",
        SENSOR_TYPES["buy_power"],
    )
    coord.smart_meters = {"sm1": {"buy_power": 10}}
    assert energy.native_value == 10
    assert energy.extra_state_attributes == {}


def test_oshirase_is_config_category() -> None:
    switch = OshiraseSwitch(
        {},
        {
            "appliance_id": "ac1",
            "name": "Living AC",
            "device": {"device_id": "dev1", "name": "Living", "firmware_version": "x"},
        },
    )
    assert switch.entity_category is EntityCategory.CONFIG
    assert switch.is_on is False
    assert switch.device_info is not None
    assert switch.device_info["identifiers"] == {(DOMAIN, "dev1")}
    # no device id
    bare = OshiraseSwitch({}, {"appliance_id": "ac2", "name": "Other", "device": {}})
    assert bare.device_info is None


async def test_oshirase_restore_and_toggle() -> None:
    switch = OshiraseSwitch({}, {"appliance_id": "ac1", "name": "Living AC", "device": {"device_id": "dev1"}})
    switch.async_write_ha_state = MagicMock()  # type: ignore[method-assign]
    switch.async_get_last_state = AsyncMock(return_value=SimpleNamespace(state="on"))  # type: ignore[method-assign]
    # async_added_to_hass also calls RestoreEntity; stub the parent path
    with patch("homeassistant.helpers.restore_state.RestoreEntity.async_added_to_hass", new=AsyncMock()):
        await switch.async_added_to_hass()
    assert switch.is_on is True
    await switch.async_turn_off()
    assert switch.is_on is False
    await switch.async_turn_on()
    assert switch.is_on is True


async def test_coordinator_auth_and_rate_limit(hass: HomeAssistant) -> None:
    api = MagicMock()
    api.get_devices = AsyncMock(side_effect=NatureRemoAuthError())
    coord = NatureRemoCoordinator(hass, api, 60)
    with pytest.raises(ConfigEntryAuthFailed):
        await coord._async_update_data()

    api.get_devices = AsyncMock(side_effect=NatureRemoRateLimitError("HTTP 429"))
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, "rate_limit") is not None

    # A successful poll clears the issue
    api.get_devices = AsyncMock(return_value=[DEVICE_LIVING])
    api.get_appliances = AsyncMock(return_value=APPLIANCES)
    api.parse_smart_meter_properties = NatureRemoAPI("tok").parse_smart_meter_properties
    await coord._async_update_data()
    assert issues.async_get_issue(DOMAIN, "rate_limit") is None
    assert coord._rate_limit_hits == 0


async def test_remove_config_entry_device(hass: HomeAssistant) -> None:
    entry = await _setup_entry(hass)
    live = SimpleNamespace(identifiers={(DOMAIN, "dev1")})
    stale = SimpleNamespace(identifiers={(DOMAIN, "gone")})
    other = SimpleNamespace(identifiers={("not_remo", "x")})
    assert await async_remove_config_entry_device(hass, entry, live) is False
    assert await async_remove_config_entry_device(hass, entry, stale) is True
    assert await async_remove_config_entry_device(hass, entry, other) is True
    # no runtime data
    bare = SimpleNamespace()
    assert await async_remove_config_entry_device(hass, bare, stale) is True  # type: ignore[arg-type]
