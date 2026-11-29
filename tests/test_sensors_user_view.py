"""Sensors and Remo devices as the user sees them (public surface only).

A Remo that only reports climate readings or motion still shows up as its own
device, every reading carries the unit and classes the energy and history
dashboards need, and the motion sensor turns off five minutes after the last
movement. Only the HTTP boundary is faked.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_registry import async_entries_for_config_entry

from custom_components.nature_remo.const import DOMAIN

from .http_boundary import NatureHTTP
from .test_scenarios import _entity_id, _poll, _setup_loaded

NOW = datetime(2026, 11, 26, 13, 0, tzinfo=UTC)


def _remo(device_id: str, name: str, events: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": device_id,
        "name": name,
        "firmware_version": f"Remo-mini/{device_id}",
        "newest_events": events,
    }


def _device(hass: HomeAssistant, device_id: str, config_entry_id: str) -> dr.DeviceEntry:
    # Find device via entity registry since devices may be cleaned up during migration
    er_reg = er.async_get(hass)
    for reg_entry in async_entries_for_config_entry(er_reg, config_entry_id):
        if device_id in reg_entry.unique_id:
            device = dr.async_get(hass).async_get(reg_entry.device_id)
            if device:
                return device
    raise AssertionError(f"Device {device_id} not found in entity registry")


@pytest.mark.parametrize(
    ("events", "unique_id", "domain"),
    [
        ({"te": {"val": 19.5}}, "nature_remo_sensor_dev7_te", "sensor"),
        ({"mo": {"created_at": "2026-11-26T12:00:00Z"}}, "dev7_motion", "binary_sensor"),
    ],
    ids=["temperature-only", "motion-only"],
)
async def test_remo_without_appliances_is_its_own_named_device(
    hass: HomeAssistant, events: dict[str, Any], unique_id: str, domain: str
) -> None:
    http = NatureHTTP()
    http.devices.append(_remo("dev7", "Study", events))
    entry = await _setup_loaded(hass, http)

    device = _device(hass, "dev7", entry.entry_id)
    assert device.name == "Study"
    assert device.manufacturer == "Nature"
    assert device.model == "Remo-mini/dev7"
    entity_id = _entity_id(hass, domain, unique_id)
    assert hass.states.get(entity_id).attributes["friendly_name"].startswith("Study ")


@pytest.mark.parametrize(
    ("unique_id", "unit", "device_class", "state_class", "value"),
    [
        ("nature_remo_sensor_dev1_te", "°C", "temperature", "measurement", "22.5"),
        ("nature_remo_sensor_dev1_hu", "%", "humidity", "measurement", "40"),
        ("nature_remo_sensor_dev1_il", None, "illuminance", "measurement", "12"),
        ("nature_remo_sensor_sm1_buy_power", "kWh", "energy", "total_increasing", "0"),
        ("nature_remo_sensor_sm1_sold_power", "kWh", "energy", "total_increasing", "2"),
        ("nature_remo_sensor_sm1_current_power", "W", "power", "measurement", "300"),
    ],
)
async def test_each_reading_has_the_unit_and_classes_dashboards_need(
    hass: HomeAssistant,
    unique_id: str,
    unit: str | None,
    device_class: str,
    state_class: str,
    value: str,
) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)

    state = hass.states.get(_entity_id(hass, "sensor", unique_id))

    assert state.state == value
    assert state.attributes.get("unit_of_measurement") == unit
    assert state.attributes["device_class"] == device_class
    assert state.attributes["state_class"] == state_class


async def test_motion_turns_off_five_minutes_after_the_last_movement(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOW)
    http = NatureHTTP()
    last = (NOW - timedelta(minutes=4)).isoformat().replace("+00:00", "Z")
    http.devices[0]["newest_events"]["mo"] = {"created_at": last}
    entry = await _setup_loaded(hass, http)
    motion_id = _entity_id(hass, "binary_sensor", "dev1_motion")

    state = hass.states.get(motion_id)
    assert state.state == "on"
    assert state.attributes["device_class"] == "motion"

    freezer.tick(timedelta(seconds=59))
    await _poll(hass, entry, http)
    assert hass.states.get(motion_id).state == "on"

    freezer.tick(timedelta(seconds=1))  # exactly five minutes
    await _poll(hass, entry, http)
    assert hass.states.get(motion_id).state == "off"
