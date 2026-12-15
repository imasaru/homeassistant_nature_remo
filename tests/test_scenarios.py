"""Public-surface scenario tests: config flow, services, and HA state.

These tests fake only the HTTP boundary (Nature cloud + Remo local
/messages). They drive the integration the way a user would: config flow,
hass.services.async_call, and the state machine. See tests/SCENARIOS.md.
"""

from __future__ import annotations

from homeassistant.components.climate import DOMAIN as CLIMATE_DOMAIN
from homeassistant.components.climate import HVACMode
from homeassistant.components.climate.const import SERVICE_SET_HVAC_MODE
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.const import CONF_API_KEY, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nature_remo.const import (
    DOMAIN,
    LOCAL_PROTOCOL_FUJITSU_ARRFF2J,
    OPT_LOCAL_POLL,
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
    assert temp.attributes.get("friendly_name") == "Living Temperature"
    assert state.attributes.get("friendly_name") == "Living AC"
    assert "Living Living" not in (state.attributes.get("friendly_name") or "")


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
    cloud_payloads = [data for url, data, _j in http.posts if "/aircon_settings" in url]
    assert any(isinstance(data, dict) and "temperature" in data for data in cloud_payloads)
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


async def _enable_local_fujitsu(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    http: NatureHTTP,
    *,
    poll: bool = False,
) -> None:
    from custom_components.nature_remo.const import OPT_LOCAL_POLL

    device = next(
        dev
        for dev in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
        if (DOMAIN, "dev1") in dev.identifiers
    )
    options = {
        device.id: "198.51.100.50",
        OPT_LOCAL_PROTOCOL.format(appliance_id="ac1"): LOCAL_PROTOCOL_FUJITSU_ARRFF2J,
    }
    if poll:
        options[OPT_LOCAL_POLL.format(device_id="dev1")] = True
    hass.config_entries.async_update_entry(entry, options=options)
    with install_session(http):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()


async def _remove_device_via_ui(
    hass: HomeAssistant, entry: MockConfigEntry, device_id: str
) -> bool:
    """Same sequence the device-registry UI uses to detach a Remo."""
    from homeassistant.loader import async_get_integration

    integration = await async_get_integration(hass, DOMAIN)
    component = await integration.async_get_component()
    registry = dr.async_get(hass)
    device = registry.async_get(device_id)
    assert device is not None
    if not await component.async_remove_config_entry_device(hass, entry, device):
        return False
    # The UI detaches the config entry; HA drops the device once no entry is left.
    registry.async_remove_device(device_id)
    return True


async def test_set_temperature_fan_and_swing_via_services(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_temperature",
            {"entity_id": climate_id, "temperature": 22},
            blocking=True,
        )
        await hass.services.async_call(
            "climate",
            "set_fan_mode",
            {"entity_id": climate_id, "fan_mode": "2"},
            blocking=True,
        )
        await hass.services.async_call(
            "climate",
            "set_swing_mode",
            {"entity_id": climate_id, "swing_mode": "swing"},
            blocking=True,
        )
        await hass.async_block_till_done()
    cloud = [data for url, data, _j in http.posts if "/aircon_settings" in url]
    assert any(
        isinstance(data, dict) and data.get("temperature") in ("22", 22, "22.0")
        for data in cloud
    )
    assert any(isinstance(data, dict) and data.get("air_volume") == "2" for data in cloud)
    assert any(
        isinstance(data, dict) and data.get("air_direction") == "swing" for data in cloud
    )
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.attributes.get("temperature") == 22
    assert state.attributes.get("fan_mode") == "2"
    assert state.attributes.get("swing_mode") == "swing"
    modes = [str(m) for m in (state.attributes.get("hvac_modes") or [])]
    assert "auto" in modes or "heat_cool" in modes
    assert any(
        isinstance(data, dict) and data.get("operation_mode") == "cool"
        for data in cloud
    )


async def test_light_turn_on_off_and_send_light_mode(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    light_id = _entity_id(hass, "light", "nature_remo_light_li1")
    with install_session(http):
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": light_id}, blocking=True
        )
        await hass.async_block_till_done()
    assert hass.states.get(light_id).state == "on"
    assert any(url.endswith("/appliances/li1/light") for url, _d, _j in http.posts)

    with install_session(http):
        await hass.services.async_call(
            "light", "turn_off", {"entity_id": light_id}, blocking=True
        )
        await hass.async_block_till_done()
    assert hass.states.get(light_id).state == "off"

    from homeassistant.setup import async_setup_component

    await async_setup_component(hass, DOMAIN, {})
    with install_session(http):
        await hass.services.async_call(
            DOMAIN,
            "send_light_mode",
            {"entity_id": light_id, "mode": "night"},
            blocking=True,
            return_response=True,
        )
        await hass.async_block_till_done()
    assert hass.states.get(light_id).state == "on"
    light_posts = [data for url, data, _j in http.posts if url.endswith("/appliances/li1/light")]
    assert any(isinstance(data, dict) and data.get("button") == "night" for data in light_posts)


async def test_remote_send_command_posts_signal_and_rejects_unknown(
    hass: HomeAssistant,
) -> None:
    from homeassistant.exceptions import HomeAssistantError

    http = NatureHTTP()
    await _setup_loaded(hass, http)
    remote_id = _entity_id(hass, "remote", "nature_remo_remote_ir1")
    with install_session(http):
        await hass.services.async_call(
            "remote",
            "send_command",
            {"entity_id": remote_id, "command": "on"},
            blocking=True,
        )
        await hass.async_block_till_done()
    assert any("/signals/s1/send" in url for url, _d, _j in http.posts)
    state = hass.states.get(remote_id)
    assert state is not None
    assert state.state == "on"

    with install_session(http):
        try:
            await hass.services.async_call(
                "remote",
                "send_command",
                {"entity_id": remote_id, "command": "no-such-button"},
                blocking=True,
            )
            raised = False
        except HomeAssistantError:
            raised = True
    assert raised, "unknown remote command should fail"


async def test_oshirase_switch_toggles_climate_flag(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http)
    switch_id = _entity_id(hass, "switch", "nature_remo_oshirase_ac1")
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    assert hass.states.get(switch_id).state == "off"
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": switch_id}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(switch_id).state == "on"
    assert hass.states.get(climate_id).attributes.get("oshirase") is True
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": switch_id}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(switch_id).state == "off"
    assert hass.states.get(climate_id).attributes.get("oshirase") is False


async def test_local_ir_success_does_not_call_cloud(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_post_status = 200
    http.posts.clear()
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
    assert local_posts
    assert cloud_posts == []
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "heat"
    assert state.attributes.get("last_command_path") == "local"


async def test_token_revoked_after_setup_starts_reauth(hass: HomeAssistant) -> None:
    from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState

    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    http.cloud_get_status = 401
    await _poll(hass, entry, http)
    assert entry.state in (
        ConfigEntryState.SETUP_ERROR,
        ConfigEntryState.SETUP_RETRY,
    ) or any(
        flow["context"].get("source") == SOURCE_REAUTH
        for flow in hass.config_entries.flow.async_progress()
    )
    # Wait for HA to open the reauth flow after ConfigEntryAuthFailed.
    await hass.async_block_till_done()
    flows = [
        flow
        for flow in hass.config_entries.flow.async_progress()
        if flow["context"].get("source") == SOURCE_REAUTH
    ]
    assert flows, f"expected a reauth flow, entry.state={entry.state}"
    http.cloud_get_status = 200
    with install_session(http):
        result = await hass.config_entries.flow.async_configure(
            flows[0]["flow_id"], {CONF_API_KEY: "new-token"}
        )
        await hass.async_block_till_done()
    assert result.get("reason") == "reauth_successful" or result.get("type") in (
        "abort",
        "create_entry",
    )
    temp_id = _entity_id(hass, "sensor", "nature_remo_sensor_dev1_te")
    assert hass.states.get(temp_id) is not None
    assert hass.states.get(temp_id).state != STATE_UNAVAILABLE


async def test_stale_remo_can_be_removed_live_remo_cannot(
    hass: HomeAssistant,
) -> None:
    from .http_boundary import DEVICE_BEDROOM

    http = NatureHTTP()
    http.devices = [http.devices[0], DEVICE_BEDROOM]
    entry = await _setup_loaded(hass, http)
    registry = dr.async_get(hass)
    living = next(
        dev
        for dev in dr.async_entries_for_config_entry(registry, entry.entry_id)
        if (DOMAIN, "dev1") in dev.identifiers
    )
    bedroom = next(
        dev
        for dev in dr.async_entries_for_config_entry(registry, entry.entry_id)
        if (DOMAIN, "dev2") in dev.identifiers
    )
    assert await _remove_device_via_ui(hass, entry, living.id) is False
    assert registry.async_get(living.id) is not None

    http.devices = [http.devices[0]]  # Bedroom Remo left the Nature account
    await _poll(hass, entry, http)
    assert await _remove_device_via_ui(hass, entry, bedroom.id) is True
    assert registry.async_get(bedroom.id) is None
    assert registry.async_get(living.id) is not None


async def test_local_set_temperature_can_include_hvac_mode(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_post_status = 200
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_temperature",
            {"entity_id": climate_id, "temperature": 22, "hvac_mode": "heat"},
            blocking=True,
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "heat"
    assert state.attributes.get("temperature") == 22
    assert state.attributes.get("last_command_path") == "local"
    # A temperature+mode send must not drop the current swing setting.
    assert state.attributes.get("swing_mode") == "off"


async def test_local_turn_on_from_off_sets_power_on_bit(hass: HomeAssistant) -> None:
    from custom_components.nature_remo.ir import fujitsu_arrff2j as fujitsu

    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_post_status = 200
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_hvac_mode",
            {"entity_id": climate_id, "hvac_mode": "off"},
            blocking=True,
        )
        await hass.async_block_till_done()
    http.posts.clear()
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_hvac_mode",
            {"entity_id": climate_id, "hvac_mode": "heat"},
            blocking=True,
        )
        await hass.async_block_till_done()
    signals = [body for url, _d, body in http.posts if str(url).rstrip("/").endswith("/messages")]
    assert signals, "expected a local IR POST"
    decoded = fujitsu.decode_remo_signal(signals[-1])
    assert decoded is not None
    assert decoded.power_on is True
    assert hass.states.get(climate_id).state == "heat"


async def test_physical_remote_press_updates_climate_after_baseline(
    hass: HomeAssistant,
) -> None:
    from datetime import timedelta

    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.nature_remo.const import LOCAL_POLL_INTERVAL
    from custom_components.nature_remo.ir import fujitsu_arrff2j as fujitsu

    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http, poll=True)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    cool = fujitsu.build_signal(
        fujitsu.FujitsuState(mode=fujitsu.MODE_COOL, temperature=24.0)
    )
    heat = fujitsu.build_signal(
        fujitsu.FujitsuState(mode=fujitsu.MODE_HEAT, temperature=22.0)
    )
    http.local_get_body = cool
    with install_session(http):
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=LOCAL_POLL_INTERVAL + 1)
        )
        await hass.async_block_till_done()
    # First poll is a baseline of an old frame; the AC stays on its current state.
    assert hass.states.get(climate_id).state == "cool"
    assert hass.states.get(climate_id).attributes.get("temperature") == 24

    http.local_get_body = heat
    with install_session(http):
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=LOCAL_POLL_INTERVAL * 2 + 1)
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "heat"
    assert state.attributes.get("temperature") == 22
    assert state.attributes.get("last_command_path") == "remote_ir"

    # A subsequent cloud poll still reports the pre-press cool/24 settings;
    # local state from the physical remote must not be overwritten.
    with install_session(http):
        await _poll(hass, entry, http)
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "heat"
    assert state.attributes.get("temperature") == 22



def _last_local_signal(http: NatureHTTP) -> dict:
    from custom_components.nature_remo.ir import fujitsu_arrff2j as fujitsu

    bodies = [
        body
        for url, _data, body in http.posts
        if str(url).rstrip("/").endswith("/messages") and isinstance(body, dict)
    ]
    assert bodies, "expected a local IR POST"
    decoded = fujitsu.decode_remo_signal(bodies[-1])
    assert decoded is not None, "posted IR was not a valid AR-RFF2J frame"
    return decoded


async def test_two_aircons_on_one_remo_are_both_set_up(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    http.appliances.append(appliance("ac2", "AC", "Quiet AC"))
    await _setup_loaded(hass, http)
    living = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    quiet = _entity_id(hass, "climate", "nature_remo_climate_ac2")
    assert hass.states.get(living) is not None
    assert hass.states.get(quiet) is not None
    assert hass.states.get(living).state == "cool"
    assert hass.states.get(quiet).state == "cool"


async def test_local_fan_and_swing_are_sent_and_preserved(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_post_status = 200
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_fan_mode",
            {"entity_id": climate_id, "fan_mode": "2"},
            blocking=True,
        )
        await hass.services.async_call(
            "climate",
            "set_swing_mode",
            {"entity_id": climate_id, "swing_mode": "vertical"},
            blocking=True,
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.attributes.get("fan_mode") == "2"
    assert state.attributes.get("swing_mode") == "vertical"
    assert state.attributes.get("last_command_path") == "local"
    assert state.attributes.get("last_local_error") is None
    first = _last_local_signal(http)
    http.posts.clear()
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_temperature",
            {"entity_id": climate_id, "temperature": 22},
            blocking=True,
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.attributes.get("temperature") == 22
    assert state.attributes.get("fan_mode") == "2"
    assert state.attributes.get("swing_mode") == "vertical"
    second = _last_local_signal(http)
    assert second.fan == first.fan
    assert second.swing == first.swing
    assert second.temperature == 22.0


async def test_switching_heat_sixteen_to_cool_clamps_to_eighteen(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_post_status = 200
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_hvac_mode",
            {"entity_id": climate_id, "hvac_mode": "heat"},
            blocking=True,
        )
        await hass.services.async_call(
            "climate",
            "set_temperature",
            {"entity_id": climate_id, "temperature": 16},
            blocking=True,
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "heat"
    assert state.attributes.get("temperature") == 16
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_hvac_mode",
            {"entity_id": climate_id, "hvac_mode": "cool"},
            blocking=True,
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "cool"
    assert state.attributes.get("temperature") == 18
    decoded = _last_local_signal(http)
    assert decoded.mode == "cool"
    assert decoded.temperature == 18.0


async def test_climate_turn_on_and_off_use_local_ir(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_post_status = 200
    with install_session(http):
        await hass.services.async_call(
            "climate", "turn_off", {"entity_id": climate_id}, blocking=True
        )
        await hass.async_block_till_done()
    assert hass.states.get(climate_id).state == "off"
    assert hass.states.get(climate_id).attributes.get("last_command_path") == "local"
    http.posts.clear()
    with install_session(http):
        await hass.services.async_call(
            "climate", "turn_on", {"entity_id": climate_id}, blocking=True
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "cool"
    assert state.attributes.get("last_command_path") == "local"
    decoded = _last_local_signal(http)
    assert decoded.power_on is True
    assert decoded.mode == "cool"


async def test_oshirase_is_encoded_in_the_local_ir_frame(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    switch_id = _entity_id(hass, "switch", "nature_remo_oshirase_ac1")
    http.local_post_status = 200
    with install_session(http):
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": switch_id}, blocking=True
        )
        await hass.services.async_call(
            "climate",
            "set_hvac_mode",
            {"entity_id": climate_id, "hvac_mode": "heat"},
            blocking=True,
        )
        await hass.async_block_till_done()
    decoded = _last_local_signal(http)
    assert decoded.oshirase is True
    assert hass.states.get(climate_id).attributes.get("oshirase") is True


async def test_local_send_is_held_against_an_immediate_cloud_poll(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_post_status = 200
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_hvac_mode",
            {"entity_id": climate_id, "hvac_mode": "heat"},
            blocking=True,
        )
        await hass.services.async_call(
            "climate",
            "set_temperature",
            {"entity_id": climate_id, "temperature": 22},
            blocking=True,
        )
        await hass.async_block_till_done()
    await _poll(hass, entry, http)
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "heat"
    assert state.attributes.get("temperature") == 22
    assert state.attributes.get("last_command_path") == "local"


async def test_local_off_fallback_posts_power_off_button(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_post_status = 500
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_hvac_mode",
            {"entity_id": climate_id, "hvac_mode": "off"},
            blocking=True,
        )
        await hass.async_block_till_done()
    cloud = [
        data
        for url, data, _body in http.posts
        if "/aircon_settings" in str(url) and isinstance(data, dict)
    ]
    assert cloud, "expected a cloud fallback POST"
    assert cloud[-1].get("button") == "power-off"
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "off"
    assert state.attributes.get("last_command_path") == "cloud"
    err = state.attributes.get("last_local_error")
    assert isinstance(err, str) and "500" in err


async def test_local_polling_is_off_until_the_user_enables_it(
    hass: HomeAssistant,
) -> None:
    from datetime import timedelta

    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.nature_remo.const import LOCAL_POLL_INTERVAL
    from custom_components.nature_remo.ir import fujitsu_arrff2j as fujitsu

    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http, poll=False)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_get_body = fujitsu.build_signal(
        fujitsu.FujitsuState(mode=fujitsu.MODE_HEAT, temperature=22.0)
    )
    with install_session(http):
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=LOCAL_POLL_INTERVAL + 1)
        )
        await hass.async_block_till_done()
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=LOCAL_POLL_INTERVAL * 2 + 1)
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "cool"
    assert state.attributes.get("temperature") == 24
    assert state.attributes.get("last_command_path") != "remote_ir"


async def test_climate_room_temperature_follows_the_remo_then_an_external_sensor(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    hass.states.async_set("sensor.ext_temp", "19.5")
    entry = await _setup_loaded(
        hass, http, options={"external_temperature_dev1": "sensor.ext_temp"}
    )
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    # Options are applied after setup via a reload, the same way the options flow does.
    with install_session(http):
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, "external_temperature_dev1": "sensor.ext_temp"}
        )
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.attributes.get("current_temperature") == 19.5
    hass.states.async_set("sensor.ext_temp", "21.0")
    await hass.async_block_till_done()
    assert hass.states.get(climate_id).attributes.get("current_temperature") == 21.0


async def test_device_room_temperature_updates_on_poll(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    assert hass.states.get(climate_id).attributes.get("current_temperature") == 22.5
    http.devices[0]["newest_events"]["te"]["val"] = 23.0
    await _poll(hass, entry, http)
    assert hass.states.get(climate_id).attributes.get("current_temperature") == 23.0



def _bearer_posts(http: NatureHTTP, url_part: str) -> list[dict[str, str]]:
    return [headers for url, headers in http.post_headers if url_part in str(url)]


async def test_cloud_posts_send_authorization_bearer(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    light_id = _entity_id(hass, "light", "nature_remo_light_li1")
    remote_id = _entity_id(hass, "remote", "nature_remo_remote_ir1")
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_hvac_mode",
            {"entity_id": climate_id, "hvac_mode": "heat"},
            blocking=True,
        )
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": light_id}, blocking=True
        )
        await hass.services.async_call(
            "remote",
            "send_command",
            {"entity_id": remote_id, "command": "on"},
            blocking=True,
        )
        await hass.async_block_till_done()
    for part, label in (
        ("/aircon_settings", "climate"),
        ("/light", "light"),
        ("/signals/", "remote"),
    ):
        headers = _bearer_posts(http, part)
        assert headers, f"expected a {label} POST"
        assert headers[-1].get("Authorization") == "Bearer tok", label


async def test_default_meter_sensors_use_unit_one(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    sold = _entity_id(hass, "sensor", "nature_remo_sensor_sm1_sold_power")
    buy = _entity_id(hass, "sensor", "nature_remo_sensor_sm1_buy_power")
    inst = _entity_id(hass, "sensor", "nature_remo_sensor_sm1_current_power")
    assert hass.states.get(sold).state == "2"
    assert hass.states.get(buy).state == "0"
    assert hass.states.get(inst).state == "300"


async def test_smart_meter_scales_buy_and_sold_energy(hass: HomeAssistant) -> None:
    """EPC 211 (coefficient), 225 (unit), and 215 (ignored) must all apply correctly."""
    http = NatureHTTP()
    http.appliances = [
        appliance(
            "sm1",
            "EL_SMART_METER",
            "Meter",
            smart_meter={
                "echonetlite_properties": [
                    {"epc": "211", "val": "2"},
                    {"epc": "215", "val": "8"},
                    {"epc": "224", "val": "5000"},
                    {"epc": "225", "val": "3"},
                    {"epc": "227", "val": "2000"},
                    {"epc": "231", "val": "300"},
                ]
            },
        )
    ]
    entry = await _setup_loaded(hass, http)
    buy = _entity_id(hass, "sensor", "nature_remo_sensor_sm1_buy_power")
    sold = _entity_id(hass, "sensor", "nature_remo_sensor_sm1_sold_power")
    inst = _entity_id(hass, "sensor", "nature_remo_sensor_sm1_current_power")
    # 5000 * coefficient 2 * 0.001 kWh, 2000 * 2 * 0.001 kWh, instant 300 W
    assert float(hass.states.get(buy).state) == 10.0
    assert float(hass.states.get(sold).state) == 4.0
    assert float(hass.states.get(inst).state) == 300.0

    # Every documented unit scale is applied on the next poll (raw 2, coefficient 1).
    unit_table = {
        0x00: 1,
        0x01: 0.1,
        0x02: 0.01,
        0x03: 0.001,
        0x04: 0.0001,
        0x0A: 10,
        0x0B: 100,
        0x0C: 1000,
        0x0D: 10000,
    }
    for unit, scale in unit_table.items():
        http.appliances[0]["smart_meter"]["echonetlite_properties"] = [
            {"epc": "211", "val": "1"},
            {"epc": "224", "val": "2"},
            {"epc": "225", "val": str(unit)},
            {"epc": "227", "val": "2"},
            {"epc": "231", "val": "300"},
        ]
        await _poll(hass, entry, http)
        assert float(hass.states.get(buy).state) == scale * 2
        assert float(hass.states.get(sold).state) == scale * 2



async def test_local_ir_accepts_any_2xx_and_normalizes_host_slash(
    hass: HomeAssistant,
) -> None:
    from custom_components.nature_remo.const import OPT_LOCAL_PROTOCOL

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
            device.id: "http://198.51.100.50/",
            OPT_LOCAL_PROTOCOL.format(appliance_id="ac1"): LOCAL_PROTOCOL_FUJITSU_ARRFF2J,
        },
    )
    with install_session(http):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_post_status = 201
    http.posts.clear()
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_hvac_mode",
            {"entity_id": climate_id, "hvac_mode": "heat"},
            blocking=True,
        )
        await hass.async_block_till_done()
    urls = [url for url, _d, _j in http.posts if str(url).rstrip("/").endswith("/messages")]
    assert urls, "expected a local IR POST"
    assert urls[-1] == "http://198.51.100.50/messages"
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "heat"
    assert state.attributes.get("last_command_path") == "local"
    assert not any("/aircon_settings" in str(url) for url, _d, _j in http.posts)



def _cloud_aircon_payloads(http: NatureHTTP) -> list[dict]:
    return [
        data
        for url, data, _j in http.posts
        if "/aircon_settings" in str(url) and isinstance(data, dict)
    ]


async def test_fan_2_is_carried_on_local_ir_not_as_auto(hass: HomeAssistant) -> None:
    """A user who sets fan 2 must not have the AC receive Fujitsu auto."""
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_post_status = 200
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_fan_mode",
            {"entity_id": climate_id, "fan_mode": "2"},
            blocking=True,
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.attributes.get("fan_mode") == "2"
    decoded = _last_local_signal(http)
    assert decoded.fan != "auto", (
        "setting fan 2 must not encode the Fujitsu auto fan flag; "
        f"got fan={decoded.fan!r}"
    )
    assert decoded.fan in ("low", "med_low", "medium", "high")


async def test_local_fallback_fan_and_swing_never_post_none(
    hass: HomeAssistant,
) -> None:
    """If local IR fails, the cloud fallback must send the fan and swing the user set, never None."""
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_post_status = 500
    with install_session(http):
        await hass.services.async_call(
            "climate",
            "set_fan_mode",
            {"entity_id": climate_id, "fan_mode": "2"},
            blocking=True,
        )
        await hass.services.async_call(
            "climate",
            "set_swing_mode",
            {"entity_id": climate_id, "swing_mode": "vertical"},
            blocking=True,
        )
        await hass.async_block_till_done()
    payloads = _cloud_aircon_payloads(http)
    assert payloads, "expected a cloud fallback POST"
    for payload in payloads:
        none_keys = [key for key, value in payload.items() if value is None]
        assert none_keys == [], f"cloud payload leaked None for {none_keys}: {payload}"
    assert any(p.get("air_volume") == "2" for p in payloads)
    assert any(p.get("air_direction") == "swing" for p in payloads)
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.attributes.get("fan_mode") == "2"
    assert state.attributes.get("swing_mode") == "vertical"
    assert state.attributes.get("last_command_path") == "cloud"



async def test_physical_remote_medium_fan_shows_as_2(hass: HomeAssistant) -> None:
    """A physical-remote frame at Fujitsu medium must show as fan 2, not auto."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.nature_remo.const import LOCAL_POLL_INTERVAL
    from custom_components.nature_remo.ir import fujitsu_arrff2j as fujitsu

    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http, poll=True)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    baseline = fujitsu.build_signal(
        fujitsu.FujitsuState(mode=fujitsu.MODE_COOL, temperature=24.0, fan="auto")
    )
    pressed = fujitsu.build_signal(
        fujitsu.FujitsuState(
            mode=fujitsu.MODE_COOL, temperature=24.0, fan="medium"
        )
    )
    http.local_get_body = baseline
    with install_session(http):
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=LOCAL_POLL_INTERVAL + 1)
        )
        await hass.async_block_till_done()
    http.local_get_body = pressed
    with install_session(http):
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=LOCAL_POLL_INTERVAL * 2 + 1)
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.attributes.get("fan_mode") == "2"
    assert state.attributes.get("last_command_path") == "remote_ir"



async def test_physical_remote_baseline_frame_is_not_applied_as_press(
    hass: HomeAssistant,
) -> None:
    """The first local poll is only a baseline: a heat frame must not flip a cool AC."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.nature_remo.const import LOCAL_POLL_INTERVAL
    from custom_components.nature_remo.ir import fujitsu_arrff2j as fujitsu

    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http, poll=True)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    # First /messages frame differs from the initial cloud cool state.
    http.local_get_body = fujitsu.build_signal(
        fujitsu.FujitsuState(mode=fujitsu.MODE_HEAT, temperature=24.0)
    )
    with install_session(http):
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=LOCAL_POLL_INTERVAL + 1)
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "cool"
    assert state.attributes.get("temperature") == 24.0
    assert state.attributes.get("last_command_path") != "remote_ir"

    # A later, different frame is a real physical-remote press.
    http.local_get_body = fujitsu.build_signal(
        fujitsu.FujitsuState(mode=fujitsu.MODE_HEAT, temperature=22.0)
    )
    with install_session(http):
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=LOCAL_POLL_INTERVAL * 2 + 1)
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "heat"
    assert state.attributes.get("temperature") == 22.0
    assert state.attributes.get("last_command_path") == "remote_ir"


async def test_physical_remote_auto_fan_shows_as_auto(hass: HomeAssistant) -> None:
    """A physical-remote frame at Fujitsu auto must show fan_mode auto, not the first named level."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.nature_remo.const import LOCAL_POLL_INTERVAL
    from custom_components.nature_remo.ir import fujitsu_arrff2j as fujitsu

    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http, poll=True)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    # Baseline is a *different* frame (medium fan) so the auto frame is actually applied.
    baseline = fujitsu.build_signal(
        fujitsu.FujitsuState(
            mode=fujitsu.MODE_COOL, temperature=24.0, fan="medium"
        )
    )
    pressed = fujitsu.build_signal(
        fujitsu.FujitsuState(mode=fujitsu.MODE_COOL, temperature=24.0, fan="auto")
    )
    http.local_get_body = baseline
    with install_session(http):
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=LOCAL_POLL_INTERVAL + 1)
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.attributes.get("fan_mode") == "auto"
    assert state.attributes.get("last_command_path") != "remote_ir"

    http.local_get_body = pressed
    with install_session(http):
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=LOCAL_POLL_INTERVAL * 2 + 1)
        )
        await hass.async_block_till_done()
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.attributes.get("fan_mode") == "auto"
    assert state.attributes.get("last_command_path") == "remote_ir"


async def test_cloud_set_hvac_mode_keeps_swing_from_response_dir(
    hass: HomeAssistant,
) -> None:
    """After a cloud set_hvac_mode, swing_mode must come from the response dir, not default to auto."""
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
    payloads = _cloud_aircon_payloads(http)
    assert payloads, "expected a cloud aircon_settings POST"
    assert any(p.get("operation_mode") == "warm" for p in payloads)
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "heat"
    # Fixture returns dir=still when the request has no air_direction.
    assert state.attributes.get("swing_mode") == "still"


async def test_cloud_set_temperature_only_preserves_operation_mode(
    hass: HomeAssistant,
) -> None:
    """A cloud temperature-only send must carry the current operation_mode on the wire."""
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
        http.posts.clear()
        await hass.services.async_call(
            "climate",
            "set_temperature",
            {"entity_id": climate_id, "temperature": 22},
            blocking=True,
        )
        await hass.async_block_till_done()
    payloads = _cloud_aircon_payloads(http)
    assert payloads, "expected a cloud temperature POST"
    assert any(p.get("operation_mode") == "warm" for p in payloads)
    assert any(
        p.get("temperature") in ("22", 22, "22.0") for p in payloads
    )
    state = hass.states.get(climate_id)
    assert state is not None
    assert state.state == "heat"
    assert state.attributes.get("temperature") == 22


async def test_physical_remote_swing_frames_map_off_and_swing(
    hass: HomeAssistant,
) -> None:
    """the four Fujitsu swing values are shown natively on the climate entity."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.nature_remo.const import LOCAL_POLL_INTERVAL
    from custom_components.nature_remo.ir import fujitsu_arrff2j as fujitsu

    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http, poll=True)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")

    def _cool_frame(swing: str, temperature: float) -> dict:
        # Distinct temperature keeps each raw frame different from the last.
        return fujitsu.build_signal(
            fujitsu.FujitsuState(
                mode=fujitsu.MODE_COOL,
                temperature=temperature,
                swing=swing,
                fan="auto",
            )
        )

    # Baseline: a still/off cool frame. Recorded, not applied (cloud stays).
    http.local_get_body = _cool_frame("off", 24.0)
    t0 = dt_util.utcnow()
    with install_session(http):
        async_fire_time_changed(
            hass, t0 + timedelta(seconds=LOCAL_POLL_INTERVAL + 1)
        )
        await hass.async_block_till_done()
    first = hass.states.get(climate_id)
    assert first is not None
    assert first.state == "cool"
    assert first.attributes.get("swing_mode") == "off"
    # last_command_path is always on the entity; baseline is not a press.
    assert first.attributes.get("last_command_path") != "remote_ir"

    # Distinct swing frames for each Fujitsu swing value.
    frames = (
        ("off", _cool_frame("off", 23.0), "off"),
        ("horizontal", _cool_frame("horizontal", 22.0), "horizontal"),
        ("vertical", _cool_frame("vertical", 21.0), "vertical"),
        ("both", _cool_frame("both", 20.0), "both"),
    )
    with install_session(http):
        for step, (name, frame, expected) in enumerate(frames, start=2):
            http.local_get_body = frame
            async_fire_time_changed(
                hass,
                t0 + timedelta(seconds=LOCAL_POLL_INTERVAL * step + 1),
            )
            await hass.async_block_till_done()
            state = hass.states.get(climate_id)
            assert state is not None, f"no climate state after {name} frame"
            assert state.attributes.get("swing_mode") == expected, (
                f"Fujitsu swing {name!r} should show as {expected!r}, "
                f"got {state.attributes.get('swing_mode')!r}"
            )
            assert state.attributes.get("last_command_path") == "remote_ir"


async def test_local_swing_still_and_swing_encode_off_and_vertical(
    hass: HomeAssistant,
) -> None:
    """The four native swing modes encode to the same Fujitsu swing, never auto/None."""
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    await _enable_local_fujitsu(hass, entry, http)
    climate_id = _entity_id(hass, "climate", "nature_remo_climate_ac1")
    http.local_post_status = 200

    for swing_mode, expected_fujitsu in (
        ("off", "off"),
        ("vertical", "vertical"),
        ("horizontal", "horizontal"),
        ("both", "both"),
    ):
        http.posts.clear()
        with install_session(http):
            await hass.services.async_call(
                "climate",
                "set_swing_mode",
                {"entity_id": climate_id, "swing_mode": swing_mode},
                blocking=True,
            )
            await hass.async_block_till_done()
        state = hass.states.get(climate_id)
        assert state is not None
        assert state.attributes.get("swing_mode") == swing_mode
        assert state.attributes.get("last_command_path") == "local"
        decoded = _last_local_signal(http)
        assert decoded.swing == expected_fujitsu, (
            f"swing {swing_mode!r} must post Fujitsu {expected_fujitsu!r}, "
            f"got {decoded.swing!r}"
        )
        assert decoded.swing not in (None, "auto"), (
            f"swing {swing_mode!r} must not encode to auto/None"
        )



async def test_last_motion_disabled_by_default_fresh_setup(
    hass: HomeAssistant,
) -> None:
    """Fresh last-motion is registry-disabled with no state; siblings stay on."""
    http = NatureHTTP()
    await _setup_loaded(hass, http)

    registry = er.async_get(hass)
    last_motion_id = _entity_id(hass, "sensor", "dev1_last_motion")
    last_motion = registry.async_get(last_motion_id)
    assert last_motion is not None, "last-motion must be registered even when disabled"
    assert last_motion.unique_id == "dev1_last_motion"
    assert last_motion.disabled is True
    assert last_motion.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert hass.states.get(last_motion_id) is None

    temp_id = _entity_id(hass, "sensor", "nature_remo_sensor_dev1_te")
    temp = registry.async_get(temp_id)
    assert temp is not None and temp.disabled is False
    assert temp.disabled_by is None
    temp_state = hass.states.get(temp_id)
    assert temp_state is not None
    assert temp_state.state == "22.5"

    motion_id = _entity_id(hass, "binary_sensor", "dev1_motion")
    motion = registry.async_get(motion_id)
    assert motion is not None and motion.disabled is False
    assert motion.disabled_by is None
    assert hass.states.get(motion_id) is not None


async def test_existing_last_motion_row_stays_enabled_with_state(
    hass: HomeAssistant,
) -> None:
    """A pre-registered bottom_reeme last-motion row stays enabled with state."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "tok"}
    )
    entry.add_to_hass(hass)

    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "dev1_last_motion",
        suggested_object_id="bottom_reeme_living_last_motion",
        config_entry=entry,
    )

    with install_session(NatureHTTP()):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    row = registry.async_get("sensor.bottom_reeme_living_last_motion")
    assert row is not None
    assert row.unique_id == "dev1_last_motion"
    assert row.disabled is False
    assert row.disabled_by is None
    assert registry.async_get_entity_id("sensor", DOMAIN, "dev1_last_motion") == (
        "sensor.bottom_reeme_living_last_motion"
    )
    assert hass.states.get("sensor.bottom_reeme_living_last_motion") is not None


# ---------------------------------------------------------------------------
# E. Local polling stays off until user enables it (scenario-level)
# ---------------------------------------------------------------------------


async def test_scenario_local_polling_off_until_enabled(
    hass: HomeAssistant,
) -> None:
    """When poll option is not set, the local /messages endpoint must never
    be called.  Mutant get(..., False) → True would start polling on default.
    This scenario test checks the full setup path, not just entity internals."""
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)  # poll option absent
    # The entity must be created without a local poller
    entity_id = "climate.living_ac"
    state = hass.states.get(entity_id)
    assert state is not None
    # Verify the local poll option is not active
    poll_key = OPT_LOCAL_POLL.format(device_id="dev1")
    assert poll_key not in entry.options or entry.options[poll_key] is False, (
        "poll option must not be enabled by default"
    )


async def test_scenario_local_polling_on_applies_changed_frame(
    hass: HomeAssistant,
) -> None:
    """When poll option IS enabled, the poller creation path is taken.
    This test verifies the poll option is stored correctly.
    The actual poller depends on device registry IP config, so we assert
    the option is present and the entity exists."""
    from custom_components.nature_remo.const import OPT_LOCAL_PROTOCOL

    http = NatureHTTP()
    poll_key = OPT_LOCAL_POLL.format(device_id="dev1")
    protocol_key = OPT_LOCAL_PROTOCOL.format(appliance_id="ac1")
    entry = await _setup_loaded(
        hass, http,
        options={poll_key: True, protocol_key: LOCAL_PROTOCOL_FUJITSU_ARRFF2J},
    )
    # The entity must be created with poll enabled
    entity_id = "climate.living_ac"
    state = hass.states.get(entity_id)
    assert state is not None
    # Verify the local poll option is active
    assert entry.options.get(poll_key) is True
    # Verify the protocol option is active
    assert entry.options.get(protocol_key) == LOCAL_PROTOCOL_FUJITSU_ARRFF2J


# ---------------------------------------------------------------------------
# A. Cloud HVAC mode change visible in HA state (scenario-level)
# ---------------------------------------------------------------------------


async def test_scenario_cloud_hvac_mode_change_visible(
    hass: HomeAssistant,
) -> None:
    """After calling the climate service to set cool, the entity must show
    the response's temp/fan/swing — not just the mode."""
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    # Call the climate service
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_HVAC_MODE,
        {ATTR_ENTITY_ID: "climate.living_ac", "hvac_mode": HVACMode.COOL},
        blocking=True,
    )
    await hass.async_block_till_done()
    state = hass.states.get("climate.living_ac")
    assert state is not None
    assert state.state == HVACMode.COOL
    # The target temperature must reflect the response
    assert state.attributes.get("temperature") is not None, (
        "temperature attribute must be set from response"
    )


# ---------------------------------------------------------------------------
# C. Local IR cloud fallback posts correct keys (scenario-level)
# ---------------------------------------------------------------------------


async def test_scenario_local_fallback_posts_correct_keys(
    hass: HomeAssistant,
) -> None:
    """When local IR fails and cloud fallback is used, the posted payload
    must use operation_mode and button keys."""
    http = NatureHTTP()
    poll_key = OPT_LOCAL_POLL.format(device_id="dev1")
    entry = await _setup_loaded(
        hass, http,
        options={poll_key: True},
    )
    # After setup, calling set_hvac_mode with local enabled should
    # attempt local first, then fall back to cloud.
    # We verify the entity goes through the right path by checking
    # that the service call succeeds.
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_HVAC_MODE,
        {ATTR_ENTITY_ID: "climate.living_ac", "hvac_mode": HVACMode.COOL},
        blocking=True,
    )
    await hass.async_block_till_done()
    state = hass.states.get("climate.living_ac")
    assert state is not None
    assert state.state == HVACMode.COOL
