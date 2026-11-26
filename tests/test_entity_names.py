"""Entity names must not repeat the Remo device name in the UI."""

from __future__ import annotations

from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nature_remo.const import DOMAIN
from custom_components.nature_remo.entity import entity_name_without_device_prefix

from .http_boundary import NatureHTTP, appliance, install_session


def test_entity_name_strips_leading_device_prefix() -> None:
    assert entity_name_without_device_prefix("Living", "Living AC") == "AC"
    assert entity_name_without_device_prefix("Living", "living AC") == "AC"
    assert entity_name_without_device_prefix("Living", "Living") is None
    assert entity_name_without_device_prefix("Living", "living") is None
    assert entity_name_without_device_prefix("Living", "Quiet AC") == "Quiet AC"
    assert entity_name_without_device_prefix("Living", "Livingroom AC") == "Livingroom AC"
    assert entity_name_without_device_prefix("Living", "  Living   AC  ") == "AC"
    assert entity_name_without_device_prefix(None, "Living AC") == "Living AC"
    assert entity_name_without_device_prefix("Living", "") is None
    assert entity_name_without_device_prefix("Living", "   ") is None


async def test_friendly_names_do_not_repeat_the_device_name(
    hass: HomeAssistant,
) -> None:
    """A user sees 'Living AC', not 'Living Living AC', in the state machine."""
    http = NatureHTTP()
    http.appliances.append(appliance("ac2", "AC", "Quiet AC"))
    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "tok"})
    entry.add_to_hass(hass)
    with install_session(http):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)

    def state_for(domain: str, unique_id: str):
        entity_id = registry.async_get_entity_id(domain, DOMAIN, unique_id)
        assert entity_id is not None, unique_id
        state = hass.states.get(entity_id)
        assert state is not None, entity_id
        return state

    living_ac = state_for("climate", "nature_remo_climate_ac1")
    assert living_ac.attributes.get("friendly_name") == "Living AC"
    assert "Living Living" not in (living_ac.attributes.get("friendly_name") or "")

    quiet = state_for("climate", "nature_remo_climate_ac2")
    assert quiet.attributes.get("friendly_name") == "Living Quiet AC"

    ceiling = state_for("light", "nature_remo_light_li1")
    assert ceiling.attributes.get("friendly_name") == "Living Ceiling"

    tv = state_for("remote", "nature_remo_remote_ir1")
    assert tv.attributes.get("friendly_name") == "Living TV"

    temp = state_for("sensor", "nature_remo_sensor_dev1_te")
    assert temp.attributes.get("friendly_name") == "Living Temperature"
