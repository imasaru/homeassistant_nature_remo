"""New Nature appliances appear without reloading the integration."""

from __future__ import annotations

from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nature_remo.const import DOMAIN

from .http_boundary import NatureHTTP, appliance, install_session


async def test_new_aircon_appears_after_cloud_refresh(hass: HomeAssistant) -> None:
    """A second AC added in the Nature app shows up on the next poll, not a reload."""
    http = NatureHTTP()
    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "tok"})
    entry.add_to_hass(hass)
    with install_session(http):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)
    assert registry.async_get_entity_id("climate", DOMAIN, "nature_remo_climate_ac1")
    assert registry.async_get_entity_id("climate", DOMAIN, "nature_remo_climate_ac2") is None
    before = {
        ent.unique_id
        for ent in registry.entities.values()
        if ent.platform == DOMAIN
    }

    http.appliances.append(appliance("ac2", "AC", "Quiet AC"))
    temp_id = registry.async_get_entity_id("sensor", DOMAIN, "nature_remo_sensor_dev1_te")
    assert temp_id is not None
    await async_setup_component(hass, "homeassistant", {})
    with install_session(http):
        await hass.services.async_call(
            "homeassistant",
            "update_entity",
            {"entity_id": temp_id},
            blocking=True,
        )
        await hass.async_block_till_done()

    assert registry.async_get_entity_id("climate", DOMAIN, "nature_remo_climate_ac2")
    ac2 = registry.async_get_entity_id("climate", DOMAIN, "nature_remo_climate_ac2")
    assert hass.states.get(ac2) is not None
    after = {
        ent.unique_id
        for ent in registry.entities.values()
        if ent.platform == DOMAIN
    }
    assert before <= after
    # Existing unique ids were not regenerated.
    assert "nature_remo_climate_ac1" in after
    # A later refresh must not duplicate ac2.
    with install_session(http):
        await hass.services.async_call(
            "homeassistant",
            "update_entity",
            {"entity_id": temp_id},
            blocking=True,
        )
        await hass.async_block_till_done()
    ac2_ids = [
        ent.entity_id
        for ent in registry.entities.values()
        if ent.unique_id == "nature_remo_climate_ac2"
    ]
    assert len(ac2_ids) == 1
