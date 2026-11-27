"""Integration setup and the send_light_mode action as the user sees them.

Covers the poll interval option actually taking effect, the stored token
being the one checked at setup, legacy entries adopting the account id,
and the send_light_mode action's response and translated errors. Only the
HTTP boundary is faked.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.nature_remo.const import DOMAIN

from .http_boundary import NatureHTTP, install_session
from .test_scenarios import _entity_id, _setup_loaded


def _device_polls(http: NatureHTTP) -> int:
    return sum(1 for url, _h in http.get_headers if url.endswith("/devices"))


@pytest.mark.parametrize(
    ("options", "early", "late"),
    [({"update_interval": 30}, 31, 31), ({}, 31, 61)],
    ids=["30s-option", "default-60s"],
)
async def test_cloud_is_polled_at_the_configured_interval(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    options: dict[str, int],
    early: int,
    late: int,
) -> None:
    http = NatureHTTP()
    with install_session(http):
        await _setup_loaded(hass, http, options=options)
        start = _device_polls(http)

        freezer.tick(timedelta(seconds=early))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        polled_early = _device_polls(http) - start

        freezer.tick(timedelta(seconds=late - early))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        polled_late = _device_polls(http) - start

    assert polled_late == 1
    assert polled_early == (1 if early == late else 0)


async def test_setup_checks_the_stored_token(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "stored"})
    entry.add_to_hass(hass)
    with install_session(http):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    users_me = [h for url, h in http.get_headers if url.endswith("/users/me")]
    assert users_me[0]["Authorization"] == "Bearer stored"


async def test_setup_with_the_cloud_down_retries_with_a_readable_reason(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    http.cloud_down = True
    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "tok"})
    entry.add_to_hass(hass)
    with install_session(http):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.reason == "Could not reach the Nature Remo cloud"


@pytest.mark.parametrize("taken", [False, True], ids=["free", "taken-by-another-entry"])
async def test_legacy_entry_adopts_the_account_id_unless_already_taken(
    hass: HomeAssistant, taken: bool
) -> None:
    if taken:
        MockConfigEntry(
            domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "other"}
        ).add_to_hass(hass)
    http = NatureHTTP()
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_API_KEY: "tok"})
    entry.add_to_hass(hass)
    with install_session(http):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.unique_id == (None if taken else "user-123")


async def test_remo_without_firmware_shows_a_generic_model(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    del http.devices[0]["firmware_version"]
    for item in http.appliances:
        item["device"].pop("firmware_version", None)
    entry = await _setup_loaded(hass, http)

    registry = dr.async_get(hass)
    # Find device via entity registry since devices may be cleaned up during migration
    er_reg = er.async_get(hass)
    entity = er_reg.async_get("sensor.living_temperature")
    device = registry.async_get(entity.device_id)
    assert device is not None
    assert device.model == "Nature Remo"


# --- send_light_mode action -------------------------------------------------


async def _light_mode(
    hass: HomeAssistant, http: NatureHTTP, data: dict[str, str]
) -> dict[str, object] | None:
    with install_session(http):
        response = await hass.services.async_call(
            DOMAIN, "send_light_mode", data, blocking=True, return_response=True
        )
        await hass.async_block_till_done()
    return response


async def test_send_light_mode_reports_success_and_updates_the_light(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    await async_setup_component(hass, DOMAIN, {})
    light_id = _entity_id(hass, "light", "nature_remo_light_li1")

    response = await _light_mode(hass, http, {"entity_id": light_id, "mode": "night"})

    assert response == {"status": "success", "appliance_id": "li1"}
    state = hass.states.get(light_id)
    assert state.state == "on"
    assert state.attributes["mode"] == "night"


async def test_send_light_mode_defaults_to_on(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    await async_setup_component(hass, DOMAIN, {})
    light_id = _entity_id(hass, "light", "nature_remo_light_li1")

    await _light_mode(hass, http, {"entity_id": light_id})

    assert http.posts[-1][1] == {"button": "on"}
    assert hass.states.get(light_id).attributes["mode"] == "on"


async def test_send_light_mode_to_a_non_remo_light_names_it(hass: HomeAssistant) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    await async_setup_component(hass, DOMAIN, {})

    with pytest.raises(ServiceValidationError) as info:
        await _light_mode(hass, http, {"entity_id": "light.kitchen", "mode": "on"})

    assert info.value.translation_domain == DOMAIN
    assert info.value.translation_key == "entity_not_found"
    assert info.value.translation_placeholders == {"entity_id": "light.kitchen"}


async def test_send_light_mode_with_the_cloud_down_reports_cannot_connect(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    await _setup_loaded(hass, http)
    await async_setup_component(hass, DOMAIN, {})
    light_id = _entity_id(hass, "light", "nature_remo_light_li1")
    http.cloud_down = True

    with pytest.raises(HomeAssistantError) as info:
        await _light_mode(hass, http, {"entity_id": light_id, "mode": "night"})

    assert info.value.translation_domain == DOMAIN
    assert info.value.translation_key == "cannot_connect"
    state = hass.states.get(light_id)
    assert state.state == "off"
    assert state.attributes["mode"] == "on"
