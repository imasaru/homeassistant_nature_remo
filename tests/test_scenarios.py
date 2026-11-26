"""Public-surface scenario tests: config flow, services, and HA state.

These tests fake only the HTTP boundary (Nature cloud + Remo local
/messages). They drive the integration the way a user would: config flow,
hass.services.async_call, and the state machine. See tests/SCENARIOS.md.
"""

from __future__ import annotations

from homeassistant.const import CONF_API_KEY, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nature_remo.const import (
    DOMAIN,
    LOCAL_PROTOCOL_FUJITSU_ARRFF2J,
    OPT_LOCAL_PROTOCOL,
)

from .http_boundary import NatureHTTP, appliance, install_session


def _entity_id(hass: HomeAssistant, domain: str, unique_id: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(domain, DOMAIN, unique_id)
    assert entity_id is not None, f"missing {domain} unique_id={unique_id}"
    return entity_id


async def _setup_loaded(hass: HomeAssistant, http: NatureHTTP, **entry_kwargs) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-123",
        data={CONF_API_KEY: "tok"},
        **entry_kwargs,
    )
    entry.add_to_hass(hass)
    with install_session(http):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def _poll(hass: HomeAssistant, entry: MockConfigEntry, http: NatureHTTP) -> None:
    """Force the next coordinator poll (the 60s interval is too slow for tests)."""
    with install_session(http):
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()


async def test_user_adds_account_and_sees_climate_and_sensors(
    hass: HomeAssistant,
) -> None:
    """Happy path: paste a token, Living AC and sensors appear as the user sees them."""
    http = NatureHTTP()
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] == "form"
    with install_session(http):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: "tok"}
        )
        await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "cool"
    assert state.attributes.get("temperature") == 24.0
    temp_id = _entity_id(hass, "sensor", "nature_remo_sensor_dev1_te")
    temp = hass.states.get(temp_id)
    assert temp is not None
    assert temp.state == "22.5"
    assert "Living" in (temp.attributes.get("friendly_name") or "")


async def test_set_hvac_mode_posts_aircon_settings_and_updates_state(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_hvac_mode",
            {"entity_id": climate_id, "hvac_mode": "heat"},
            blocking=True,
        )
        await hass.async_block_till_done()
    assert any("/appliances/ac1/aircon_settings" in url for url, _d, _j in http.posts)
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "heat"


async def test_cloud_down_makes_sensors_unavailable_then_recovery(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    temp_id = _entity_id(hass, "sensor", "nature_remo_sensor_dev1_te")
    assert hass.states.get(temp_id).state == "22.5"

    http.cloud_down = True
    await _poll(hass, entry, http)
    assert hass.states.get(temp_id).state == STATE_UNAVAILABLE

    http.cloud_down = False
    http.devices[0]["newest_events"]["te"]["val"] = 23.0
    await _poll(hass, entry, http)
    recovered = hass.states.get(temp_id)
    assert recovered is not None
    assert recovered.state != STATE_UNAVAILABLE
    assert recovered.state == "23.0"


async def test_cloud_down_cloud_climate_unavailable_local_climate_stays(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    device = next(
        dev
        for dev in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
        if ("nature_remo", "dev1") in dev.identifiers or (DOMAIN, "dev1") in dev.identifiers
    )
    hass.config_entries.async_update_entry(
        entry,
        options={
            device.id: "198.51.100.50",
            OPT_LOCAL_PROTOCOL.format(appliance_id="ac1"): LOCAL_PROTOCOL_FUJITSU_ARRFF2J,
        },
    )
    with install_session(http):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()

    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    temp_id = _entity_id(hass, "sensor", "nature_remo_sensor_dev1_te")
    assert hass.states.get(climate_id) is not None

    http.cloud_down = True
    await _poll(hass, entry, http)
    assert hass.states.get(temp_id).state == STATE_UNAVAILABLE
    local_state = hass.states.get(climate_id)
    assert local_state is not None
    assert local_state.state != STATE_UNAVAILABLE


async def test_local_ir_failure_falls_back_to_cloud(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    device = next(
        dev
        for dev in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
        if (DOMAIN, "dev1") in dev.identifiers
    )
    hass.config_entries.async_update_entry(
        entry,
        options={
            device.id: "198.51.100.50",
            OPT_LOCAL_PROTOCOL.format(appliance_id="ac1"): LOCAL_PROTOCOL_FUJITSU_ARRFF2J,
        },
    )
    with install_session(http):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()

    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_post_status = 500
    http.cloud_post_status = 200
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_hvac_mode",
            {"entity_id": climate_id, "hvac_mode": "heat"},
            blocking=True,
        )
        await hass.async_block_till_done()

    local_posts = [url for url, _d, _j in http.posts if url.rstrip("/").endswith("/messages")]
    cloud_posts = [url for url, _d, _j in http.posts if "/aircon_settings" in url]
    assert local_posts, "expected a local IR POST"
    assert cloud_posts, "expected cloud fallback POST"
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "heat"
    assert state.attributes.get("last_command_path") == "cloud"


async def test_429_storm_opens_repair_and_clears_on_recovery(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    temp_id = _entity_id(hass, "sensor", "nature_remo_sensor_dev1_te")

    http.cloud_get_status = 429
    for _ in range(3):
        await _poll(hass, entry, http)

    issue = ir.async_get(hass).async_get_issue(DOMAIN, "rate_limit")
    assert issue is not None
    assert hass.states.get(temp_id).state == STATE_UNAVAILABLE

    http.cloud_get_status = 200
    await _poll(hass, entry, http)
    assert ir.async_get(hass).async_get_issue(DOMAIN, "rate_limit") is None
    assert hass.states.get(temp_id).state != STATE_UNAVAILABLE


async def test_rejected_token_does_not_create_entry(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    http.cloud_get_status = 401
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    with install_session(http):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: "bad"}
        )
    assert result["type"] == "form"
    assert result["errors"]
    assert hass.config_entries.async_entries(DOMAIN) == []
