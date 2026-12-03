"""Existing unique_ids and custom entity_ids (including bottom_reeme_*) stay put."""

from __future__ import annotations

from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nature_remo.const import DOMAIN

from .http_boundary import NatureHTTP, install_session

# Frozen unique ids for the recorded Nature payloads in http_boundary.py.
# Do not change these; they are what existing entity registry rows are keyed by.
EXPECTED_UNIQUE_IDS = {
    ("climate", "nature_remo_climate_ac1"),
    ("light", "nature_remo_light_li1"),
    ("remote", "nature_remo_remote_ac1"),
    ("remote", "nature_remo_remote_li1"),
    ("remote", "nature_remo_remote_ir1"),
    ("sensor", "nature_remo_sensor_dev1_te"),
    ("sensor", "nature_remo_sensor_dev1_hu"),
    ("sensor", "nature_remo_sensor_dev1_il"),
    ("binary_sensor", "dev1_motion"),
    ("sensor", "dev1_last_motion"),
    ("sensor", "nature_remo_sensor_sm1_buy_power"),
    ("sensor", "nature_remo_sensor_sm1_sold_power"),
    ("sensor", "nature_remo_sensor_sm1_current_power"),
}

# A live dashboard slug that must survive has-entity-name.
CUSTOM_ENTITY_IDS = {
    ("climate", "nature_remo_climate_ac1"): "climate.bottom_reeme_nature_remo_living_room_fujitsu",
    ("light", "nature_remo_light_li1"): "light.bottom_reeme_ceiling",
    ("sensor", "nature_remo_sensor_dev1_te"): "sensor.bottom_reeme_living_temperature",
    ("binary_sensor", "dev1_motion"): "binary_sensor.bottom_reeme_living_motion",
    ("sensor", "dev1_last_motion"): "sensor.bottom_reeme_living_last_motion",
}


async def test_existing_entity_ids_and_unique_ids_are_unchanged(
    hass: HomeAssistant,
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "tok"})
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    for (domain, unique_id), entity_id in CUSTOM_ENTITY_IDS.items():
        suggested = entity_id.split(".", 1)[1]
        registry.async_get_or_create(
            domain,
            DOMAIN,
            unique_id,
            suggested_object_id=suggested,
            config_entry=entry,
        )

    http = NatureHTTP()
    with install_session(http):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    found = {
        (ent.domain, ent.unique_id)
        for ent in registry.entities.values()
        if ent.platform == DOMAIN or ent.config_entry_id == entry.entry_id
    }
    missing = EXPECTED_UNIQUE_IDS - found
    assert not missing, f"unique ids missing after setup: {missing}"

    for (domain, unique_id), entity_id in CUSTOM_ENTITY_IDS.items():
        row = registry.async_get(entity_id)
        current = registry.async_get_entity_id(domain, DOMAIN, unique_id)
        assert row is not None, (
            f"{entity_id} disappeared (unique_id {unique_id} is now {current})"
        )
        assert row.unique_id == unique_id
        assert current == entity_id
        assert hass.states.get(entity_id) is not None, (
            f"no state for {entity_id}; current entity_id for {unique_id} is {current}"
        )
        siblings = [
            ent.entity_id
            for ent in registry.entities.values()
            if ent.unique_id == unique_id and ent.entity_id != entity_id
        ]
        assert siblings == [], f"{entity_id} was duplicated as {siblings}"
        if unique_id == "dev1_last_motion":
            # Pre-created last-motion stays enabled; only a fresh row is disabled.
            assert row.disabled is False
            assert row.disabled_by is None


async def test_motion_sensor_migration_removes_old_registry_entry(
    hass: HomeAssistant,
) -> None:
    """Old motion sensor registry entries are removed so the binary_sensor
    platform can recreate them with the correct domain."""
    from custom_components.nature_remo import _async_migrate_motion_entity_domain
    from custom_components.nature_remo.const import DOMAIN

    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-456", data={CONF_API_KEY: "tok"})
    entry.add_to_hass(hass)
    registry = er.async_get(hass)

    # Pre-create a sensor registry entry for the motion sensor
    # (simulating what existed before the migration).
    motion_row = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "dev1_motion",
        suggested_object_id="dev1_motion",
        config_entry=entry,
    )
    assert motion_row.domain == "sensor"
    assert motion_row.unique_id == "dev1_motion"

    # Pre-create a non-motion sensor entry (should NOT be removed).
    last_motion_row = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "dev1_last_motion",
        suggested_object_id="dev1_last_motion",
        config_entry=entry,
    )
    assert last_motion_row.domain == "sensor"
    assert last_motion_row.unique_id == "dev1_last_motion"

    # Run the migration function directly.
    _async_migrate_motion_entity_domain(hass, entry)

    # The old sensor registry entry must be gone.
    old_row = registry.async_get("sensor.dev1_motion")
    assert old_row is None, "Old sensor registry entry should be removed"

    # The last-motion sensor (non-motion) must still exist.
    last_motion_row = registry.async_get("sensor.dev1_last_motion")
    assert last_motion_row is not None


async def test_motion_sensor_migration_keeps_object_id_and_customizations(
    hass: HomeAssistant,
) -> None:
    """A renamed, area-assigned, hidden motion sensor keeps all of that as a
    binary_sensor with the same object_id and unique_id."""
    from homeassistant.helpers import area_registry as ar

    from custom_components.nature_remo import _async_migrate_motion_entity_domain

    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-789", data={CONF_API_KEY: "tok"})
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    area = ar.async_get(hass).async_create("Hallway")
    old = registry.async_get_or_create(
        "sensor", DOMAIN, "dev1_motion",
        suggested_object_id="hall_motion", config_entry=entry,
        hidden_by=er.RegistryEntryHider.USER,
    )
    registry.async_update_entity(
        old.entity_id, name="Hall presence", icon="mdi:walk",
        area_id=area.id, labels={"security"},
    )
    disabled = registry.async_get_or_create(
        "sensor", DOMAIN, "dev2_motion",
        suggested_object_id="den_motion", config_entry=entry,
        disabled_by=er.RegistryEntryDisabler.USER,
    )

    _async_migrate_motion_entity_domain(hass, entry)
    # Running it twice (e.g. a later reload) must be harmless.
    _async_migrate_motion_entity_domain(hass, entry)

    assert registry.async_get(old.entity_id) is None
    assert registry.async_get(disabled.entity_id) is None
    row = registry.async_get("binary_sensor.hall_motion")
    assert row is not None
    assert row.unique_id == "dev1_motion"
    assert row.config_entry_id == entry.entry_id
    assert row.name == "Hall presence"
    assert row.icon == "mdi:walk"
    assert row.area_id == area.id
    assert row.labels == {"security"}
    assert row.hidden_by is er.RegistryEntryHider.USER
    den = registry.async_get("binary_sensor.den_motion")
    assert den is not None
    assert den.disabled_by is er.RegistryEntryDisabler.USER
    assert [
        e.entity_id for e in registry.entities.values() if e.unique_id == "dev1_motion"
    ] == ["binary_sensor.hall_motion"]


async def test_migrated_motion_row_is_reused_by_the_platform_on_setup(
    hass: HomeAssistant,
) -> None:
    """After a real setup the old sensor row becomes binary_sensor.<same id>,
    not a fresh binary_sensor.<default name> next to it."""
    http = NatureHTTP()
    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-1", data={CONF_API_KEY: "tok"})
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor", DOMAIN, "dev1_motion",
        suggested_object_id="my_old_motion", config_entry=entry,
    )
    with install_session(http):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    rows = [e for e in registry.entities.values() if e.unique_id == "dev1_motion"]
    assert [r.entity_id for r in rows] == ["binary_sensor.my_old_motion"]
    assert hass.states.get("binary_sensor.my_old_motion") is not None
