"""Discovery matching through the zeroconf flow (public surface only).

A Remo advertised over mDNS must be recognised when it carries the same
identity as a Remo the user already set up, its stored local IP must follow
the new address, and the integration must reload only when that is the one
way to get local IR working again. Unrelated TXT keys must never cause a
match. No network, no IR is sent.
"""

from __future__ import annotations

from ipaddress import IPv4Address
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nature_remo.const import DOMAIN
from custom_components.nature_remo.local_api import NatureRemoLocalAPI

from .test_discovery import (
    DISCOVERY_HOST,
    INSTANCE,
    OLD_HOST,
    FakeZeroconfServiceInfo,
    _info,
    _start_discovery,
)

REMO_MAC = "aa:bb:cc:9d:31:82"
NATURE_DEVICE_ID = "5a1b2c3d-0000-4000-8000-00000000abcd"


def _entry_with_remo(
    hass: HomeAssistant,
    *,
    connections: set[tuple[str, str]] | None = None,
    serial_number: str | None = None,
    extra_options: dict[str, Any] | None = None,
) -> tuple[MockConfigEntry, dr.DeviceEntry]:
    """An account whose Remo device stores OLD_HOST as its local IP."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "tok"}
    )
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, NATURE_DEVICE_ID)},
        connections=connections or set(),
        serial_number=serial_number,
        name="Living",
    )
    hass.config_entries.async_update_entry(
        entry, options={device.id: OLD_HOST, **(extra_options or {})}
    )
    return entry, device


def _anonymous_info(properties: dict[str, Any] | None = None) -> FakeZeroconfServiceInfo:
    """An advertisement whose instance and hostname carry no identity."""
    ip = IPv4Address(DISCOVERY_HOST)
    return FakeZeroconfServiceInfo(
        ip_address=ip,
        ip_addresses=[ip],
        port=80,
        hostname="remo.local.",
        type="_remo._tcp.local.",
        name="Remo._remo._tcp.local.",
        properties=properties or {},
    )


@pytest.mark.parametrize(
    "properties",
    [
        {"mac": "AA:BB:CC:9D:31:82"},
        {"MAC": "aabbcc9d3182"},
        {"mac_address": "AA-BB-CC-9D-31-82"},
        {"bt_mac_address": b"aa:bb:cc:9d:31:82"},
    ],
    ids=["colon-upper", "upper-key-bare-hex", "dashes", "bytes"],
)
async def test_known_remo_is_recognised_by_mac_in_any_txt_form(
    hass: HomeAssistant, properties: dict[str, Any]
) -> None:
    """A MAC in TXT matches the Remo's MAC connection however it is written."""
    entry, device = _entry_with_remo(hass, connections={(dr.CONNECTION_NETWORK_MAC, REMO_MAC)})

    result = await _start_discovery(hass, _anonymous_info(properties))

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.options[device.id] == DISCOVERY_HOST


async def test_known_remo_is_recognised_by_the_serial_suffix_in_its_instance_name(
    hass: HomeAssistant,
) -> None:
    """"Remo-9D3182" is the last six hex digits of the Remo's MAC."""
    entry, device = _entry_with_remo(hass, connections={(dr.CONNECTION_NETWORK_MAC, REMO_MAC)})

    result = await _start_discovery(hass, _info(instance=INSTANCE))

    assert result["type"] is FlowResultType.ABORT
    assert entry.options[device.id] == DISCOVERY_HOST


async def test_instance_name_falls_back_to_the_hostname(hass: HomeAssistant) -> None:
    """With no service name, the hostname (without .local) identifies the Remo."""
    entry, device = _entry_with_remo(hass, connections={(dr.CONNECTION_NETWORK_MAC, REMO_MAC)})
    ip = IPv4Address(DISCOVERY_HOST)
    info = FakeZeroconfServiceInfo(
        ip_address=ip,
        ip_addresses=[ip],
        port=80,
        hostname=f"{INSTANCE}.local.",
        type="_remo._tcp.local.",
        name="",
    )

    result = await _start_discovery(hass, info)

    assert result["type"] is FlowResultType.ABORT
    assert entry.options[device.id] == DISCOVERY_HOST


async def test_txt_id_matching_the_nature_device_id_updates_that_remo(
    hass: HomeAssistant,
) -> None:
    """TXT "id" equal to the Nature device id is enough; other keys before it are skipped."""
    entry, device = _entry_with_remo(hass)

    result = await _start_discovery(
        hass,
        _anonymous_info({"model": "Living", "id": NATURE_DEVICE_ID.upper()}),
    )

    assert result["type"] is FlowResultType.ABORT
    assert entry.options[device.id] == DISCOVERY_HOST


async def test_unrelated_txt_keys_never_match_a_known_remo(hass: HomeAssistant) -> None:
    """A TXT "model"/"version" that happens to equal the device name is not identity."""
    entry, device = _entry_with_remo(hass)

    result = await _start_discovery(
        hass, _anonymous_info({"model": "Living", "version": NATURE_DEVICE_ID})
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "zeroconf_confirm"
    assert entry.options[device.id] == OLD_HOST


async def test_short_serial_does_not_match_a_remo_by_partial_mac(
    hass: HomeAssistant,
) -> None:
    """Fewer than six hex digits is too little to claim a known Remo."""
    entry, device = _entry_with_remo(hass, connections={(dr.CONNECTION_NETWORK_MAC, REMO_MAC)})

    result = await _start_discovery(hass, _info(instance="Remo-3182"))

    assert result["type"] is FlowResultType.FORM
    assert entry.options[device.id] == OLD_HOST


async def test_new_ip_reloads_a_loaded_entry_when_local_ir_has_no_live_client(
    hass: HomeAssistant,
) -> None:
    """Local IR is configured but was never started: reload so it can start."""
    entry, device = _entry_with_remo(
        hass,
        serial_number=INSTANCE,
        extra_options={"local_protocol_ac1": "fujitsu_arrff2j"},
    )
    entry.mock_state(hass, ConfigEntryState.LOADED)
    entry.runtime_data = SimpleNamespace(local_apis={})

    with patch.object(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    ) as reload:
        result = await _start_discovery(hass)
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert entry.options[device.id] == DISCOVERY_HOST
    reload.assert_awaited_once_with(entry.entry_id)


@pytest.mark.parametrize(
    ("state", "protocol"),
    [
        (ConfigEntryState.NOT_LOADED, "fujitsu_arrff2j"),
        (ConfigEntryState.LOADED, "none"),
    ],
    ids=["entry-not-loaded", "local-ir-off"],
)
async def test_new_ip_does_not_reload_when_nothing_would_start(
    hass: HomeAssistant, state: ConfigEntryState, protocol: str
) -> None:
    """An unloaded entry picks up the IP at setup; cloud-only needs no reload."""
    entry, device = _entry_with_remo(
        hass,
        serial_number=INSTANCE,
        extra_options={"local_protocol_ac1": protocol},
    )
    entry.mock_state(hass, state)
    entry.runtime_data = SimpleNamespace(local_apis={})

    with patch.object(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    ) as reload:
        await _start_discovery(hass)
        await hass.async_block_till_done()

    assert entry.options[device.id] == DISCOVERY_HOST
    reload.assert_not_awaited()


async def test_live_client_retargeted_in_place_on_a_loaded_entry_without_reload(
    hass: HomeAssistant,
) -> None:
    """A running LAN client follows the new IP; no reload interrupts climate."""
    entry, _device = _entry_with_remo(
        hass,
        serial_number=INSTANCE,
        extra_options={"local_protocol_ac1": "fujitsu_arrff2j"},
    )
    entry.mock_state(hass, ConfigEntryState.LOADED)
    client = NatureRemoLocalAPI(SimpleNamespace(), OLD_HOST)
    entry.runtime_data = SimpleNamespace(local_apis={NATURE_DEVICE_ID: client})

    with patch.object(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    ) as reload:
        await _start_discovery(hass)
        await hass.async_block_till_done()

    assert client.host == DISCOVERY_HOST
    reload.assert_not_awaited()
