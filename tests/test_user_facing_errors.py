"""Lights, IR remotes and repairs as the user sees them (public surface only).

Covers what a service call does on the cloud, what state and attributes the
user then sees, and the translated error the user gets when something cannot
be done. Only the HTTP boundary is faked.
"""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.nature_remo.const import DOMAIN

from .http_boundary import DEVICE_BEDROOM, NatureHTTP, appliance, install_session
from .test_scenarios import _entity_id, _poll, _remove_device_via_ui, _setup_loaded


async def _call(
    hass: HomeAssistant, http: NatureHTTP, domain: str, service: str, data: dict[str, Any]
) -> None:
    with install_session(http):
        await hass.services.async_call(domain, service, data, blocking=True)
        await hass.async_block_till_done()


async def _expect_error(
    hass: HomeAssistant, http: NatureHTTP, domain: str, service: str, data: dict[str, Any]
) -> HomeAssistantError:
    with pytest.raises(HomeAssistantError) as info:
        await _call(hass, http, domain, service, data)
    assert info.value.translation_domain == DOMAIN
    return info.value


def _posts_to(http: NatureHTTP, suffix: str) -> list[Any]:
    return [data for url, data, _j in http.posts if url.rstrip("/").endswith(suffix)]


# --- Lights -----------------------------------------------------------------


async def test_light_starts_off_in_on_mode_until_the_cloud_reports(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    state = hass.states.get(_entity_id(hass, "light", "nature_remo_light_li1"))

    assert state.state == "off"
    assert state.attributes["mode"] == "on"
    assert state.attributes["supported_color_modes"] == ["onoff"]
    assert state.attributes["friendly_name"] == "Living Ceiling"


async def test_light_name_does_not_repeat_the_remo_name(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    http.appliances.append(appliance("li2", "LIGHT", "Living Lamp"))
    http.appliances.append(appliance("ir2", "IR", "Living TV", signals=[{"name": "on", "id": "s9"}]))
    await _setup_loaded(hass, http)

    lamp = hass.states.get(_entity_id(hass, "light", "nature_remo_light_li2"))
    tv = hass.states.get(_entity_id(hass, "remote", "nature_remo_remote_ir2"))
    assert lamp.attributes["friendly_name"] == "Living Lamp"
    assert tv.attributes["friendly_name"] == "Living TV"


async def test_light_follows_the_cloud_state_and_buttons(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    light_id = _entity_id(hass, "light", "nature_remo_light_li1")
    await async_setup_component(hass, DOMAIN, {})

    http.appliances[1]["light"] = {
        "state": {"power": "off", "last_button": "night"},
        "buttons": [{"name": "on"}, {"name": "off"}, {"name": "bright"}],
    }
    await _poll(hass, entry, http)
    state = hass.states.get(light_id)
    assert state.state == "off"
    assert state.attributes["mode"] == "night"

    # "bright" exists on this light, so the mode service accepts it.
    with install_session(http):
        await hass.services.async_call(
            DOMAIN, "send_light_mode", {"entity_id": light_id, "mode": "bright"},
            blocking=True, return_response=True,
        )
        await hass.async_block_till_done()
    assert {"button": "bright"} in _posts_to(http, "/appliances/li1/light")
    assert hass.states.get(light_id).attributes["mode"] == "bright"

    http.appliances[1]["light"] = {"state": {"power": "on"}, "buttons": []}
    await _poll(hass, entry, http)
    state = hass.states.get(light_id)
    assert state.state == "on"
    assert state.attributes["mode"] == "on"


async def test_light_turn_off_posts_off_and_shows_off_mode(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    light_id = _entity_id(hass, "light", "nature_remo_light_li1")

    await _call(hass, http, "light", "turn_on", {"entity_id": light_id})
    await _call(hass, http, "light", "turn_off", {"entity_id": light_id})

    assert _posts_to(http, "/appliances/li1/light")[-1] == {"button": "off"}
    state = hass.states.get(light_id)
    assert state.state == "off"
    assert state.attributes["mode"] == "off"


async def test_light_mode_off_turns_the_light_off(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    light_id = _entity_id(hass, "light", "nature_remo_light_li1")
    await async_setup_component(hass, DOMAIN, {})
    await _call(hass, http, "light", "turn_on", {"entity_id": light_id})

    with install_session(http):
        await hass.services.async_call(
            DOMAIN, "send_light_mode", {"entity_id": light_id, "mode": "off"},
            blocking=True, return_response=True,
        )
        await hass.async_block_till_done()

    state = hass.states.get(light_id)
    assert state.state == "off"
    assert state.attributes["mode"] == "off"


async def test_unsupported_light_mode_is_refused_without_sending(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    light_id = _entity_id(hass, "light", "nature_remo_light_li1")
    await async_setup_component(hass, DOMAIN, {})

    with pytest.raises(HomeAssistantError) as info, install_session(http):
        await hass.services.async_call(
            DOMAIN, "send_light_mode", {"entity_id": light_id, "mode": "party"},
            blocking=True, return_response=True,
        )

    assert info.value.translation_domain == DOMAIN
    assert info.value.translation_key == "unsupported_mode"
    assert info.value.translation_placeholders == {"mode": "party"}
    assert _posts_to(http, "/appliances/li1/light") == []
    assert hass.states.get(light_id).state == "off"


@pytest.mark.parametrize("service", ["turn_on", "turn_off"])
async def test_light_command_with_cloud_down_reports_cannot_connect(
    hass: HomeAssistant, service: str
) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    light_id = _entity_id(hass, "light", "nature_remo_light_li1")
    http.cloud_down = True

    err = await _expect_error(hass, http, "light", service, {"entity_id": light_id})

    assert err.translation_key == "cannot_connect"
    assert hass.states.get(light_id).attributes["mode"] == "on"


# --- IR remotes -------------------------------------------------------------


def _with_power_remote(http: NatureHTTP, signals: list[dict[str, str]]) -> None:
    http.appliances.append(appliance("ir9", "IR", "Fan", signals=signals))


async def test_remote_starts_off_and_lists_its_buttons(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    _with_power_remote(http, [{"name": "On", "id": "s-on"}, {"name": "Swing", "id": "s-sw"}])
    await _setup_loaded(hass, http)
    state = hass.states.get(_entity_id(hass, "remote", "nature_remo_remote_ir9"))

    assert state.state == "off"
    assert state.attributes["available_commands"] == ["on", "swing"]
    assert state.attributes["command"] == "off"


@pytest.mark.parametrize(
    "signals",
    [
        [{"name": "on", "id": "s-on"}, {"name": "off", "id": "s-off"}],
        [{"name": "オン", "id": "s-on"}, {"name": "オフ", "id": "s-off"}],
    ],
    ids=["english", "japanese"],
)
async def test_remote_power_sends_the_on_and_off_buttons(
    hass: HomeAssistant, signals: list[dict[str, str]]
) -> None:
    http = NatureHTTP()
    _with_power_remote(http, signals)
    await _setup_loaded(hass, http)
    remote_id = _entity_id(hass, "remote", "nature_remo_remote_ir9")

    await _call(hass, http, "remote", "turn_on", {"entity_id": remote_id})
    assert hass.states.get(remote_id).state == "on"
    assert http.posts[-1][0].endswith("/signals/s-on/send")

    await _call(hass, http, "remote", "turn_off", {"entity_id": remote_id})
    assert hass.states.get(remote_id).state == "off"
    assert http.posts[-1][0].endswith("/signals/s-off/send")


@pytest.mark.parametrize(
    ("service", "missing", "signals"),
    [
        ("turn_on", "on", [{"name": "off", "id": "s-off"}]),
        ("turn_off", "off", [{"name": "on", "id": "s-on"}]),
    ],
)
async def test_remote_without_a_power_button_explains_which_is_missing(
    hass: HomeAssistant, service: str, missing: str, signals: list[dict[str, str]]
) -> None:
    http = NatureHTTP()
    _with_power_remote(http, signals)
    await _setup_loaded(hass, http)
    remote_id = _entity_id(hass, "remote", "nature_remo_remote_ir9")
    before = len(http.posts)

    err = await _expect_error(hass, http, "remote", service, {"entity_id": remote_id})

    assert err.translation_key == "power_command_missing"
    assert err.translation_placeholders == {"command": missing, "name": "Living Fan"}
    assert len(http.posts) == before


async def test_remote_without_power_button_uses_full_name_when_already_prefixed(
    hass: HomeAssistant,
) -> None:
    """When nickname already starts with device name, use nickname as-is."""
    http = NatureHTTP()
    http.appliances.append(appliance("ir10", "IR", "Living Fan", signals=[{"name": "off", "id": "s-off"}]))
    await _setup_loaded(hass, http)
    remote_id = _entity_id(hass, "remote", "nature_remo_remote_ir10")
    before = len(http.posts)

    err = await _expect_error(hass, http, "remote", "turn_on", {"entity_id": remote_id})

    assert err.translation_key == "power_command_missing"
    assert err.translation_placeholders == {"command": "on", "name": "Living Fan"}
    assert len(http.posts) == before


@pytest.mark.parametrize(
    ("service", "data"),
    [
        ("turn_on", {}),
        ("turn_off", {}),
        ("send_command", {"command": "on"}),
    ],
)
async def test_remote_with_cloud_down_reports_cannot_connect(
    hass: HomeAssistant, service: str, data: dict[str, Any]
) -> None:
    http = NatureHTTP()
    _with_power_remote(http, [{"name": "on", "id": "s-on"}, {"name": "off", "id": "s-off"}])
    await _setup_loaded(hass, http)
    remote_id = _entity_id(hass, "remote", "nature_remo_remote_ir9")
    http.cloud_down = True

    err = await _expect_error(
        hass, http, "remote", service, {"entity_id": remote_id, **data}
    )

    assert err.translation_key == "cannot_connect"
    assert hass.states.get(remote_id).attributes["command"] == "off"


async def test_unknown_remote_command_names_the_command(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    remote_id = _entity_id(hass, "remote", "nature_remo_remote_ir1")

    err = await _expect_error(
        hass, http, "remote", "send_command",
        {"entity_id": remote_id, "command": "no-such-button"},
    )

    assert err.translation_key == "unknown_command"
    assert err.translation_placeholders == {"command": "no-such-button"}


# --- Repairs and device removal ---------------------------------------------


async def test_rate_limit_repair_needs_three_429s_in_a_row(hass: HomeAssistant) -> None:
    """A good poll resets the count, so 2 + ok + 2 does not raise a repair."""
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    issues = ir.async_get(hass)

    for status in (429, 429, 200, 429, 429):
        http.cloud_get_status = status
        await _poll(hass, entry, http)
    assert issues.async_get_issue(DOMAIN, "rate_limit") is None

    await _poll(hass, entry, http)
    issue = issues.async_get_issue(DOMAIN, "rate_limit")
    assert issue is not None
    assert issue.is_fixable is False
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.translation_key == "rate_limit"


async def test_remo_still_used_by_an_appliance_cannot_be_removed(
    hass: HomeAssistant,
) -> None:
    """The Bedroom Remo left /devices but its AC still points at it."""
    http = NatureHTTP()
    http.devices = [http.devices[0], DEVICE_BEDROOM]
    bedroom_ac = appliance("ac2", "AC", "Bedroom AC")
    bedroom_ac["device"] = {"id": "dev2", "name": "Bedroom", "firmware_version": "Remo/1.0.0"}
    http.appliances.append(bedroom_ac)
    entry = await _setup_loaded(hass, http)
    registry = dr.async_get(hass)
    bedroom = next(
        dev
        for dev in dr.async_entries_for_config_entry(registry, entry.entry_id)
        if (DOMAIN, "dev2") in dev.identifiers
    )

    http.devices = [http.devices[0]]
    await _poll(hass, entry, http)

    assert await _remove_device_via_ui(hass, entry, bedroom.id) is False
    assert registry.async_get(bedroom.id) is not None


async def test_light_state_without_a_button_list_still_updates(
    hass: HomeAssistant,
) -> None:
    """Some cloud replies omit "buttons"; the light must still follow power."""
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    light_id = _entity_id(hass, "light", "nature_remo_light_li1")

    http.appliances[1]["light"] = {"state": {"power": "on", "last_button": "on"}}
    await _poll(hass, entry, http)

    state = hass.states.get(light_id)
    assert state.state == "on"
    assert state.attributes["mode"] == "on"


async def test_light_with_empty_button_list_allows_on_off(
    hass: HomeAssistant,
) -> None:
    """A light that reports no buttons must still accept turn_on/turn_off."""
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http)
    light_id = _entity_id(hass, "light", "nature_remo_light_li1")

    # Simulate cloud reply with no buttons at all.
    http.appliances[1]["light"] = {"state": {"power": "off"}}
    await _poll(hass, entry, http)

    # turn_on should succeed even with an empty button list.
    await _call(hass, http, "light", "turn_on", {"entity_id": light_id})
    assert hass.states.get(light_id).state == "on"
    assert _posts_to(http, "/appliances/li1/light")[-1] == {"button": "on"}

    # turn_off should also succeed.
    await _call(hass, http, "light", "turn_off", {"entity_id": light_id})
    assert hass.states.get(light_id).state == "off"
    assert _posts_to(http, "/appliances/li1/light")[-1] == {"button": "off"}
