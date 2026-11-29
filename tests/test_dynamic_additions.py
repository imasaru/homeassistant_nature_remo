"""Things added to the Nature account later appear without a reload.

Covers Remos, readings, smart meters and oshirase switches that show up on a
later poll, next to ones already known. Only the HTTP boundary is faked.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.nature_remo.const import DOMAIN

from .http_boundary import NatureHTTP, appliance
from .test_scenarios import _poll, _setup_loaded


def _has(hass: HomeAssistant, domain: str, unique_id: str) -> bool:
    return er.async_get(hass).async_get_entity_id(domain, DOMAIN, unique_id) is not None


async def test_remo_added_later_gets_its_readings_and_motion(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    assert not _has(hass, "sensor", "nature_remo_sensor_dev7_te")

    http.devices.append(
        {
            "id": "dev7",
            "name": "Study",
            "firmware_version": "Remo/1.0.0",
            "newest_events": {
                "te": {"val": 18.0},
                "mo": {"created_at": "2026-11-26T12:00:00Z"},
            },
        }
    )
    await _poll(hass, entry, http)

    assert _has(hass, "sensor", "nature_remo_sensor_dev7_te")
    assert _has(hass, "binary_sensor", "dev7_motion")
    assert _has(hass, "sensor", "dev7_last_motion")
    assert _has(hass, "sensor", "nature_remo_sensor_dev1_te")


async def test_remo_that_starts_reporting_humidity_gets_a_humidity_sensor(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    http.devices[0]["newest_events"] = {"te": {"val": 22.5}}
    entry = await _setup_loaded(hass, http)
    assert not _has(hass, "sensor", "nature_remo_sensor_dev1_hu")

    http.devices[0]["newest_events"]["hu"] = {"val": 41}
    await _poll(hass, entry, http)

    assert _has(hass, "sensor", "nature_remo_sensor_dev1_hu")


async def test_smart_meter_added_later_gets_its_energy_sensors(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    meter = next(a for a in http.appliances if a["id"] == "sm1")
    second = {**meter, "id": "sm2", "nickname": "Annex meter"}
    http.appliances.append(second)

    await _poll(hass, entry, http)

    for key in ("buy_power", "sold_power", "current_power"):
        assert _has(hass, "sensor", f"nature_remo_sensor_sm2_{key}")


async def test_oshirase_switch_only_for_the_local_ir_aircon(hass: HomeAssistant) -> None:
    """A cloud-only AC listed first must not hide the AR-RFF2J AC's switch."""
    http = NatureHTTP()
    http.appliances.insert(0, appliance("ac0", "AC", "Den AC"))
    await _setup_loaded(hass, http, options={"local_protocol_ac1": "fujitsu_arrff2j"})

    assert _has(hass, "switch", "nature_remo_oshirase_ac1")
    assert not _has(hass, "switch", "nature_remo_oshirase_ac0")
