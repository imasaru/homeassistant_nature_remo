"""The Nature Remo integration."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.typing import ConfigType
from homeassistant.util.json import JsonValueType

from .api import (
    NatureRemoAPI,
    NatureRemoAuthError,
    NatureRemoConnectionError,
    async_get_user,
)
from .const import DEFAULT_UPDATE_INTERVAL, DOMAIN
from .coordinator import NatureRemoCoordinator
from .local_api import NatureRemoLocalAPI

_LOGGER = logging.getLogger(__name__)
PLATFORMS = ["binary_sensor", "button", "climate", "light", "sensor", "remote", "switch"]


@dataclass
class NatureRemoRuntimeData:
    """Objects shared by the platforms of one config entry."""

    api: NatureRemoAPI
    coordinator: NatureRemoCoordinator
    # お知らせ (notification beep) toggle per AC appliance id: switch -> climate
    oshirase: dict[str, bool] = field(default_factory=dict)
    # Shared LAN clients, keyed by Remo device id, so discovery can update the host
    local_apis: dict[str, NatureRemoLocalAPI] = field(default_factory=dict)
    local_pollers: dict[str, Any] = field(default_factory=dict)


type NatureRemoConfigEntry = ConfigEntry[NatureRemoRuntimeData]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


def _async_migrate_motion_entity_domain(
    hass: HomeAssistant, entry: NatureRemoConfigEntry
) -> None:
    """Migrate motion entities from sensor → binary_sensor domain.

    The motion binary sensor was always implemented as BinarySensorEntity, but
    the entity registry may have registered it as "sensor" for existing users
    who set up the integration before the migration date.  The old row is
    replaced by a binary_sensor row with the same unique_id and object_id
    (sensor.x_motion -> binary_sensor.x_motion), carrying over the user's
    name, icon, area, labels and enabled/hidden choices.  Only the domain
    part of the entity_id changes.
    """
    registry = er.async_get(hass)
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if not (
            reg_entry.domain == "sensor"
            and reg_entry.platform == DOMAIN
            and "motion" in reg_entry.unique_id
            and "last_motion" not in reg_entry.unique_id
        ):
            continue
        old_entity_id = reg_entry.entity_id
        registry.async_remove(old_entity_id)
        if registry.async_get_entity_id("binary_sensor", DOMAIN, reg_entry.unique_id):
            continue
        new_row = registry.async_get_or_create(
            "binary_sensor",
            DOMAIN,
            reg_entry.unique_id,
            suggested_object_id=old_entity_id.split(".", 1)[1],
            config_entry=entry,
            device_id=reg_entry.device_id,
            disabled_by=reg_entry.disabled_by,
            hidden_by=reg_entry.hidden_by,
        )
        registry.async_update_entity(
            new_row.entity_id,
            name=reg_entry.name,
            icon=reg_entry.icon,
            area_id=reg_entry.area_id,
            labels=set(reg_entry.labels),
        )
        _LOGGER.info(
            "Migrated motion sensor %s to %s", old_entity_id, new_row.entity_id
        )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration actions once, not per config entry."""

    async def handle_send_light_mode(call: ServiceCall) -> dict[str, JsonValueType]:
        """Send a light mode (on, off, night, ...) to a Nature Remo light."""
        entity_id = call.data.get("entity_id")
        mode = call.data.get("mode", "on")

        light_entity = None
        api: NatureRemoAPI | None = None
        for entry in hass.config_entries.async_entries(DOMAIN):
            runtime = getattr(entry, "runtime_data", None)
            if runtime is None:
                continue
            light_entity = runtime.coordinator.entity_map.get(entity_id)
            if light_entity is not None:
                api = runtime.api
                break
        if light_entity is None or api is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="entity_not_found",
                translation_placeholders={"entity_id": str(entity_id)},
            )
        if mode not in light_entity._supported_effects:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unsupported_mode",
                translation_placeholders={"mode": str(mode)},
            )

        try:
            await api.send_light_command(light_entity._appliance_id, mode)
        except (NatureRemoAuthError, NatureRemoConnectionError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from err

        light_entity._last_mode = mode
        light_entity._is_on = mode != "off"
        light_entity.async_write_ha_state()

        return {"status": "success", "appliance_id": light_entity._appliance_id}

    hass.services.async_register(
        DOMAIN,
        "send_light_mode",
        handle_send_light_mode,
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: NatureRemoConfigEntry) -> bool:
    """Set up Nature Remo from a config entry.

    The token is checked first so a revoked token starts re-authentication
    and an unreachable cloud makes Home Assistant retry later.
    """

    async def _async_reload_on_options_change(hass: HomeAssistant, entry: NatureRemoConfigEntry) -> None:
        """Reload the config entry when options change."""
        await hass.config_entries.async_reload(entry.entry_id)

    entry.async_on_unload(entry.add_update_listener(_async_reload_on_options_change))

    # Migration: motion entities were previously registered as "sensor" domain.
    # Re-register them as "binary_sensor" keeping the unique_id, object_id and
    # the user's customizations (only the entity_id's domain part changes).
    _async_migrate_motion_entity_domain(hass, entry)
    token: str = entry.data[CONF_API_KEY]
    try:
        user = await async_get_user(async_get_clientsession(hass), token)
    except NatureRemoAuthError as err:
        raise ConfigEntryAuthFailed(
            translation_domain=DOMAIN, translation_key="invalid_auth"
        ) from err
    except NatureRemoConnectionError as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="cannot_connect"
        ) from err

    # Migration: entries created before 0.4.0 have no unique id. Adopt the
    # Nature account id so the account cannot be added twice. Entity unique
    # ids are not touched.
    user_id = str(user.get("id") or "")
    if entry.unique_id is None and user_id:
        taken = any(
            other.unique_id == user_id
            for other in hass.config_entries.async_entries(DOMAIN)
            if other.entry_id != entry.entry_id
        )
        if not taken:
            hass.config_entries.async_update_entry(entry, unique_id=user_id)

    _async_remove_orphaned_lock_entities(hass, entry)

    api = NatureRemoAPI(token, async_get_clientsession(hass))
    update_interval = entry.options.get("update_interval", DEFAULT_UPDATE_INTERVAL)
    coordinator = NatureRemoCoordinator(hass, api, update_interval)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = NatureRemoRuntimeData(api=api, coordinator=coordinator)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _async_remove_orphaned_lock_entities(
    hass: HomeAssistant, entry: NatureRemoConfigEntry
) -> None:
    """Remove lock entities left from the old read-only Qrio lock platform.

    The lock platform was removed in 0.4.0 (the Nature Remo API cannot report
    or control a Qrio lock), so its registry entries would stay orphaned.
    """
    registry = er.async_get(hass)
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if reg_entry.domain == "lock" and reg_entry.platform == DOMAIN:
            _LOGGER.info("Removing retired Nature Remo lock entity %s", reg_entry.entity_id)
            registry.async_remove(reg_entry.entity_id)


async def async_unload_entry(hass: HomeAssistant, entry: NatureRemoConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant,
    entry: NatureRemoConfigEntry,
    device_entry: DeviceEntry,
) -> bool:
    """Allow removing a device that is no longer on this Nature account."""
    runtime = getattr(entry, "runtime_data", None)
    if runtime is None:
        return True
    coordinator = runtime.coordinator
    live_ids = set(coordinator.devices)
    live_ids.update(
        info.get("device", {}).get("device_id", "")
        for group in (
            coordinator.aircons,
            coordinator.lights,
            coordinator.ir_remotes,
            coordinator.smart_meters,
        )
        for info in group.values()
    )
    live_ids.discard("")
    for domain, ident in device_entry.identifiers:
        if domain == DOMAIN and ident in live_ids:
            return False
    return True
