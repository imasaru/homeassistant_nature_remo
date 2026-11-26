"""Zeroconf discovery tests for Nature Remo (no network, no IR sent)."""

from __future__ import annotations

from dataclasses import dataclass, field
from ipaddress import IPv4Address
from typing import Any
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nature_remo.api import NatureRemoAuthError
from custom_components.nature_remo.const import DOMAIN

USER = {"id": "user-123", "nickname": "Home"}
FLOW_GET_USER = "custom_components.nature_remo.config_flow.async_get_user"

DISCOVERY_HOST = "203.0.113.50"
OLD_HOST = "203.0.113.10"
INSTANCE = "Remo-9D3182"


@dataclass
class FakeZeroconfServiceInfo:
    """Stand-in for homeassistant.components.zeroconf.ZeroconfServiceInfo.

    The venv does not install the zeroconf package, so the real class cannot
    be imported without pulling in that dependency.
    """

    ip_address: IPv4Address
    ip_addresses: list[IPv4Address]
    port: int | None
    hostname: str
    type: str
    name: str
    properties: dict[str, Any] = field(default_factory=dict)

    @property
    def host(self) -> str:
        return str(self.ip_address)


def _info(
    host: str = DISCOVERY_HOST,
    instance: str = INSTANCE,
    properties: dict[str, Any] | None = None,
) -> FakeZeroconfServiceInfo:
    ip = IPv4Address(host)
    return FakeZeroconfServiceInfo(
        ip_address=ip,
        ip_addresses=[ip],
        port=80,
        hostname=f"{instance}.local.",
        type="_remo._tcp.local.",
        name=f"{instance}._remo._tcp.local.",
        properties=properties or {},
    )


async def _start_discovery(
    hass: HomeAssistant, info: FakeZeroconfServiceInfo | None = None
) -> dict[str, Any]:
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_ZEROCONF},
        data=info or _info(),
    )


async def test_discovery_new_device_confirm_creates_entry(hass: HomeAssistant) -> None:
    """A new Remo asks for the token, then creates a config entry."""
    result = await _start_discovery(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "zeroconf_confirm"
    assert result["description_placeholders"] == {
        "name": INSTANCE,
        "host": DISCOVERY_HOST,
    }

    with (
        patch(FLOW_GET_USER, return_value=USER),
        patch("custom_components.nature_remo.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: " tok "}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home"
    assert result["data"] == {CONF_API_KEY: "tok"}
    assert result["result"].unique_id == "user-123"


async def test_discovery_known_device_updates_ip(hass: HomeAssistant) -> None:
    """A Remo already in the registry has its stored local IP updated."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "tok"}
    )
    entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    device = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "remo-dev-1")},
        serial_number=INSTANCE,
        name="Living Remo",
    )
    hass.config_entries.async_update_entry(entry, options={device.id: OLD_HOST})

    result = await _start_discovery(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.options[device.id] == DISCOVERY_HOST


async def test_discovery_already_configured_same_ip(hass: HomeAssistant) -> None:
    """Discovering a Remo whose stored IP is already current just aborts."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-123",
        data={CONF_API_KEY: "tok"},
        options={"some-device-id": DISCOVERY_HOST},
    )
    entry.add_to_hass(hass)

    result = await _start_discovery(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.options["some-device-id"] == DISCOVERY_HOST


async def test_discovery_already_configured_account(hass: HomeAssistant) -> None:
    """Confirming a new Remo with a token for an existing account aborts."""
    MockConfigEntry(
        domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "old"}
    ).add_to_hass(hass)

    result = await _start_discovery(hass)
    assert result["type"] is FlowResultType.FORM

    with patch(FLOW_GET_USER, return_value=USER):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: "new"}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_discovery_invalid_token(hass: HomeAssistant) -> None:
    """A rejected token leaves the confirm form open with an error."""
    result = await _start_discovery(hass)
    with patch(FLOW_GET_USER, side_effect=NatureRemoAuthError):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: "bad"}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "zeroconf_confirm"
    assert result["errors"] == {"base": "invalid_auth"}

    with (
        patch(FLOW_GET_USER, return_value=USER),
        patch("custom_components.nature_remo.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: "good"}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "user-123"


def test_discovery_identifier_helpers() -> None:
    from custom_components.nature_remo.config_flow import (
        _discovery_identifiers,
        _mac_forms,
        _property_text,
        _zeroconf_host,
        _zeroconf_instance_name,
    )

    assert "9d3182" in _mac_forms("9D:31:82")
    assert "aa:bb:cc:dd:ee:ff" in _mac_forms("AA-BB-CC-DD-EE-FF")
    assert _property_text(None) is None
    assert _property_text(b"serial-1") == "serial-1"
    assert _property_text(b"\xff") is None
    assert _property_text("  ") is None

    info = _info(properties={"serial": b"Remo-9D3182", "ignored": "x"})
    idents = _discovery_identifiers(info, DISCOVERY_HOST)
    assert "203.0.113.50" in idents
    assert "remo-9d3182" in idents
    assert _zeroconf_host(info) == DISCOVERY_HOST
    assert _zeroconf_instance_name(info) == INSTANCE

    nameless = FakeZeroconfServiceInfo(
        ip_address=IPv4Address(DISCOVERY_HOST),
        ip_addresses=[IPv4Address(DISCOVERY_HOST)],
        port=80,
        hostname="kitchen.local.",
        type="_remo._tcp.local.",
        name="",
        properties={},
    )
    assert _zeroconf_instance_name(nameless) == "kitchen"


async def test_discovery_updates_live_local_client(hass: HomeAssistant) -> None:
    """A rediscovered Remo updates the live LAN client host without a reload."""
    from types import SimpleNamespace

    from custom_components.nature_remo.config_flow import async_apply_discovered_host
    from custom_components.nature_remo.const import DOMAIN
    from custom_components.nature_remo.local_api import NatureRemoLocalAPI

    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "tok"}
    )
    entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    device = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "dev1")},
        serial_number=INSTANCE,
        name="Living Remo",
    )
    hass.config_entries.async_update_entry(entry, options={device.id: OLD_HOST})
    client = NatureRemoLocalAPI(SimpleNamespace(), OLD_HOST)
    entry.runtime_data = SimpleNamespace(local_apis={"dev1": client})

    async_apply_discovered_host(hass, entry, device.id, DISCOVERY_HOST)
    assert entry.options[device.id] == DISCOVERY_HOST
    assert client.host == DISCOVERY_HOST



async def test_discovery_ignores_other_integration_with_same_ip(
    hass: HomeAssistant,
) -> None:
    """A different integration that happens to store this IP is not a Remo."""
    other = MockConfigEntry(
        domain="other",
        unique_id="other-1",
        data={},
        options={"host": DISCOVERY_HOST},
    )
    other.add_to_hass(hass)

    result = await _start_discovery(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "zeroconf_confirm"
    assert other.options["host"] == DISCOVERY_HOST


async def test_discovery_does_not_treat_protocol_options_as_a_known_remo(
    hass: HomeAssistant,
) -> None:
    """String options like local_protocol must not count as a stored Remo IP."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-123",
        data={CONF_API_KEY: "tok"},
        options={
            "local_protocol_abc": "fujitsu_arrff2j",
            "update_interval": 60,
        },
    )
    entry.add_to_hass(hass)

    result = await _start_discovery(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "zeroconf_confirm"
    assert entry.options["local_protocol_abc"] == "fujitsu_arrff2j"


async def test_discovery_updates_only_the_matching_remo_not_a_sibling(
    hass: HomeAssistant,
) -> None:
    """A Remo on an entry that also has an AC keeps the sibling's stored host."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "tok"}
    )
    entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    sibling = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "nature_remo_climate_ac1")},
        name="Living AC",
    )
    remo = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "remo-dev-1")},
        serial_number=INSTANCE,
        name="Living Remo",
    )
    sibling_host = "203.0.113.99"
    hass.config_entries.async_update_entry(
        entry, options={sibling.id: sibling_host, remo.id: OLD_HOST}
    )

    result = await _start_discovery(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.options[remo.id] == DISCOVERY_HOST
    assert entry.options[sibling.id] == sibling_host


async def test_discovery_updates_only_the_matching_live_client_without_reload(
    hass: HomeAssistant,
) -> None:
    """Two live LAN clients: only the advertised Remo is updated, and no reload."""
    from types import SimpleNamespace

    from custom_components.nature_remo.local_api import NatureRemoLocalAPI

    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "tok"}
    )
    entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    remo = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "dev1")},
        serial_number=INSTANCE,
        name="Living Remo",
    )
    other_host = "203.0.113.99"
    hass.config_entries.async_update_entry(
        entry,
        options={
            remo.id: OLD_HOST,
            "other-device": other_host,
            # Local IR is enabled, so a failed in-place update would reload.
            "local_protocol_dev1": "fujitsu_arrff2j",
        },
    )
    client_a = NatureRemoLocalAPI(SimpleNamespace(), OLD_HOST)
    client_b = NatureRemoLocalAPI(SimpleNamespace(), other_host)
    entry.runtime_data = SimpleNamespace(local_apis={"dev1": client_a, "dev2": client_b})

    with patch.object(hass.config_entries, "async_reload") as reload:
        result = await _start_discovery(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.options[remo.id] == DISCOVERY_HOST
    assert client_a.host == DISCOVERY_HOST
    assert client_b.host == other_host
    reload.assert_not_called()
