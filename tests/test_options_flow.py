"""Options flow as the user sees it: which fields appear, what they default to,
and exactly which stored options a save writes (public surface only).

The HTTP boundary is faked; the flow is driven through
hass.config_entries.options like the UI does.
"""

from __future__ import annotations

from typing import Any

import pytest
import voluptuous as vol
from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_registry import async_entries_for_config_entry
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nature_remo.const import DOMAIN

from .http_boundary import NatureHTTP, install_session
from .test_scenarios import _setup_loaded

EN = {
    "interval": "Update Interval (seconds)",
    "ip": "Living : IP Address",
    "temp": "Living : External Temperature Sensor",
    "humidity": "Living : External Humidity Sensor",
    "poll": "Living : Detect remote presses via local API (poll /messages)",
    "proto": "Nature Remo Living AC : Local IR protocol (none = cloud)",
}
JA = {
    "interval": "更新間隔（秒）",
    "ip": "Living ：IPアドレス",
    "temp": "Living ：外部温度センサー",
    "humidity": "Living ：外部湿度センサー",
    "poll": "Living ：ローカルAPIでリモコン操作を検知（/messagesをポーリング）",
    "proto": "Nature Remo Living AC ：ローカルIRプロトコル（none=クラウド）",
}


def _remo_device(hass: HomeAssistant, entry: MockConfigEntry) -> dr.DeviceEntry:
    return next(
        dev
        for dev in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
        if (DOMAIN, "dev1") in dev.identifiers
    )


def _fields(result: Any) -> dict[str, Any]:
    return {str(key): key for key in result["data_schema"].schema}


def _default(marker: Any) -> Any:
    return marker.default() if callable(marker.default) else None


def _notification(hass: HomeAssistant) -> dict[str, Any] | None:
    notes = persistent_notification._async_get_or_create_notifications(hass)
    return notes.get("nature_remo_reload_needed")


async def _loaded(hass: HomeAssistant, **options: Any) -> MockConfigEntry:
    await async_setup_component(hass, "persistent_notification", {})
    return await _setup_loaded(hass, NatureHTTP(), options=options)


async def test_options_form_offers_interval_per_remo_fields_and_per_ac_protocol(
    hass: HomeAssistant,
) -> None:
    entry = await _loaded(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    assert set(_fields(result)) == set(EN.values())


@pytest.mark.parametrize("language, labels", [("en", EN), ("ja", JA)])
async def test_options_save_writes_each_field_to_its_stored_key(
    hass: HomeAssistant, language: str, labels: dict[str, str]
) -> None:
    entry = await _loaded(hass)
    device = _remo_device(hass, entry)
    hass.config.language = language

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            labels["interval"]: 30,
            labels["ip"]: "198.51.100.50",
            labels["temp"]: "sensor.hall_temperature",
            labels["humidity"]: "sensor.hall_humidity",
            labels["poll"]: True,
            labels["proto"]: "fujitsu_arrff2j",
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert dict(entry.options) == {
        "update_interval": 30,
        device.id: "198.51.100.50",
        "external_temperature_dev1": "sensor.hall_temperature",
        "external_humidity_dev1": "sensor.hall_humidity",
        "local_poll_dev1": True,
        "local_protocol_ac1": "fujitsu_arrff2j",
    }


@pytest.mark.parametrize(
    "language, title, message",
    [
        ("en", "Reload Required", "Please reload the Nature Remo integration to apply changes."),
        ("ja", "再読み込みが必要です", "Nature Remoの統合を再読み込みしてください。"),
    ],
)
async def test_options_save_tells_the_user_to_reload_in_their_language(
    hass: HomeAssistant, language: str, title: str, message: str
) -> None:
    entry = await _loaded(hass)
    hass.config.language = language

    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {})

    note = _notification(hass)
    assert note is not None
    assert note["title"] == title
    assert note["message"] == message


async def test_options_form_defaults_show_the_stored_settings(
    hass: HomeAssistant,
) -> None:
    entry = await _loaded(hass)
    device = _remo_device(hass, entry)
    hass.config_entries.async_update_entry(
        entry,
        options={
            "update_interval": 90,
            device.id: "198.51.100.50",
            "external_temperature_dev1": "sensor.hall_temperature",
            "external_humidity_dev1": "sensor.hall_humidity",
            "local_poll_dev1": True,
            "local_protocol_ac1": "fujitsu_arrff2j",
        },
    )

    result = await hass.config_entries.options.async_init(entry.entry_id)
    fields = _fields(result)

    assert _default(fields[EN["interval"]]) == 90
    assert _default(fields[EN["ip"]]) == "198.51.100.50"
    assert _default(fields[EN["poll"]]) is True
    assert _default(fields[EN["proto"]]) == "fujitsu_arrff2j"
    assert fields[EN["temp"]].description == {"suggested_value": "sensor.hall_temperature"}
    assert fields[EN["humidity"]].description == {"suggested_value": "sensor.hall_humidity"}


async def test_options_form_defaults_for_a_new_entry(hass: HomeAssistant) -> None:
    entry = await _loaded(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    fields = _fields(result)

    assert _default(fields[EN["interval"]]) == 60
    assert _default(fields[EN["ip"]]) == ""
    assert _default(fields[EN["poll"]]) is False
    assert _default(fields[EN["proto"]]) == "none"
    assert fields[EN["temp"]].description == {"suggested_value": None}


async def test_interval_only_accepts_the_offered_choices(hass: HomeAssistant) -> None:
    entry = await _loaded(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    validator = result["data_schema"].schema[_fields(result)[EN["interval"]]]

    assert validator(30) == 30 and validator(60) == 60 and validator(90) == 90
    with pytest.raises(vol.Invalid):
        validator(45)


async def test_saving_options_while_the_cloud_is_down_keeps_local_ir_protocols(
    hass: HomeAssistant,
) -> None:
    """With the cloud down the AC list is unknown; saving must not wipe local IR."""
    await async_setup_component(hass, "persistent_notification", {})
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "tok"}
    )
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "dev1")},
        name="Living",
    )
    hass.config_entries.async_update_entry(
        entry,
        options={
            device.id: "198.51.100.50",
            "local_protocol_ac1": "fujitsu_arrff2j",
        },
    )
    http = NatureHTTP()
    http.cloud_down = True
    with install_session(http):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert EN["proto"] not in _fields(result)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {EN["interval"]: 30, EN["ip"]: "198.51.100.51"}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["local_protocol_ac1"] == "fujitsu_arrff2j"
    assert entry.options[device.id] == "198.51.100.51"
    assert entry.options["update_interval"] == 30


async def test_clearing_an_external_sensor_removes_it(hass: HomeAssistant) -> None:
    entry = await _loaded(hass)
    device = _remo_device(hass, entry)
    hass.config_entries.async_update_entry(
        entry,
        options={device.id: "", "external_temperature_dev1": "sensor.hall_temperature"},
    )

    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {EN["interval"]: 60}
    )

    assert "external_temperature_dev1" not in entry.options


async def test_only_this_accounts_remos_are_offered(hass: HomeAssistant) -> None:
    entry = await _loaded(hass)
    registry = dr.async_get(hass)
    registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={("not_remo", "orphan")},
        name="Orphan",
    )
    other = MockConfigEntry(domain=DOMAIN, unique_id="user-999", data={CONF_API_KEY: "x"})
    other.add_to_hass(hass)
    registry.async_get_or_create(
        config_entry_id=other.entry_id,
        identifiers={(DOMAIN, "dev9")},
        name="Cottage",
    )

    result = await hass.config_entries.options.async_init(entry.entry_id)
    labels = set(_fields(result))

    assert not any(label.startswith(("Orphan", "Cottage")) for label in labels)
    assert set(labels) == set(EN.values())


async def test_renamed_remo_uses_the_users_name(hass: HomeAssistant) -> None:
    entry = await _loaded(hass)
    device = _remo_device(hass, entry)
    dr.async_get(hass).async_update_device(device.id, name_by_user="Den")

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert "Den : IP Address" in _fields(result)
    assert EN["ip"] not in _fields(result)


async def test_two_remos_with_the_same_name_each_get_their_own_fields(
    hass: HomeAssistant,
) -> None:
    """Two unrenamed "Remo mini"s must not share one IP field."""
    await async_setup_component(hass, "persistent_notification", {})
    http = NatureHTTP()
    http.devices = [
        {**http.devices[0], "id": "aaaa-111111", "name": "Remo mini"},
        {**http.devices[0], "id": "bbbb-222222", "name": "Remo mini"},
    ]
    http.appliances = []
    entry = await _setup_loaded(hass, http)
    registry = dr.async_get(hass)
    # Find devices via entity registry since devices may be cleaned up during migration
    er_reg = er.async_get(hass)
    def _find_device(device_id: str):
        for reg_entry in async_entries_for_config_entry(er_reg, entry.entry_id):
            if device_id in reg_entry.unique_id:
                return registry.async_get(reg_entry.device_id)
        return None
    first = _find_device("aaaa-111111")
    second = _find_device("bbbb-222222")

    result = await hass.config_entries.options.async_init(entry.entry_id)
    ip_labels = sorted(label for label in _fields(result) if label.endswith("IP Address"))
    assert len(ip_labels) == 2
    assert ip_labels == ["Remo mini (111111) : IP Address", "Remo mini (222222) : IP Address"]

    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {ip_labels[0]: "198.51.100.61", ip_labels[1]: "198.51.100.62"},
    )

    assert entry.options[first.id] == "198.51.100.61"
    assert entry.options[second.id] == "198.51.100.62"
