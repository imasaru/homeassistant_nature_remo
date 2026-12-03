"""Coordinator update success and failure (no network, no IR)."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import ClientError
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.nature_remo.api import NatureRemoAPI
from custom_components.nature_remo.coordinator import NatureRemoCoordinator
from custom_components.nature_remo.const import DOMAIN

DEVICE_LIVING = {
    "id": "dev1",
    "name": "Living",
    "firmware_version": "Remo/1.0.0",
    "newest_events": {
        "te": {"val": 22.5},
        "hu": {"val": 40},
        "il": {"val": 12},
        "mo": {"created_at": "2026-11-12T15:00:00Z"},
    },
}
DEVICE_BEDROOM = {
    "id": "dev2",
    "name": "Bedroom",
    "firmware_version": "Remo/1.0.0",
    "newest_events": {"te": {"val": 20.0}},
}
DEVICE_HALL = {
    "id": "dev3",
    "name": "Hall",
    "firmware_version": "Remo/1.0.0",
    "newest_events": {"mo": {}},  # motion event without created_at
}


def _appliance(
    appliance_id: str,
    typ: str,
    name: str,
    signals: list[dict[str, str]] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": appliance_id,
        "type": typ,
        "nickname": name,
        "device": {
            "id": "dev1",
            "name": "Living",
            "firmware_version": "Remo/1.0.0",
        },
        "signals": signals or [],
    }
    data.update(extra)
    return data


APPLIANCES = [
    _appliance("ac1", "AC", "Living AC", [{"name": "on", "id": "s-on"}]),
    _appliance("ac2", "AC", "Quiet AC"),
    _appliance("li1", "LIGHT", "Ceiling", [{"name": "off", "id": "s-off"}]),
    _appliance("li2", "LIGHT", "Lamp"),
    _appliance("ir1", "IR", "TV", [{"name": "on", "id": "s1"}]),
    _appliance("ir2", "IR", "Fan"),
    _appliance(
        "sm1",
        "EL_SMART_METER",
        "Meter",
        smart_meter={
            "echonetlite_properties": [
                {"epc": "211", "val": "1"},
                {"epc": "215", "val": "8"},
                {"epc": "224", "val": "10"},
                {"epc": "225", "val": "0"},
                {"epc": "227", "val": "2"},
                {"epc": "231", "val": "300"},
                {"epc": "999", "val": "x"},  # unknown + non-int val
            ]
        },
    ),
    _appliance("other", "UNKNOWN", "X"),
]


def _mock_api(devices: Any, appliances: Any) -> MagicMock:
    api = MagicMock()
    api.get_devices = AsyncMock(return_value=devices)
    api.get_appliances = AsyncMock(return_value=appliances)
    api.parse_smart_meter_properties = NatureRemoAPI("tok").parse_smart_meter_properties
    return api


async def test_coordinator_parses_devices_and_appliances(hass: HomeAssistant) -> None:
    coord = NatureRemoCoordinator(
        hass,
        _mock_api([DEVICE_LIVING, DEVICE_BEDROOM, DEVICE_HALL], APPLIANCES),
        60,
    )
    data = await coord._async_update_data()
    assert "ac1" in data
    assert coord.devices["dev1"]["name"] == "Living"
    assert "dev1" in coord.motion_sensors
    assert coord.motion_sensors["dev1"]["last_motion"] is not None
    assert "dev2" not in coord.motion_sensors
    assert "dev3" not in coord.motion_sensors
    assert "ac1" in coord.aircons and "ac1" in coord.ir_remotes
    assert "ac2" in coord.aircons and "ac2" not in coord.ir_remotes
    assert "li1" in coord.lights and "li1" in coord.ir_remotes
    assert "li2" in coord.lights and "li2" not in coord.ir_remotes
    assert "ir1" in coord.ir_remotes and "ir2" not in coord.ir_remotes
    meter = coord.smart_meters["sm1"]
    assert meter["buy_power"] == 10
    assert meter["sold_power"] == 2
    assert meter["current_power"] == 300


async def test_coordinator_none_payloads_are_empty(hass: HomeAssistant) -> None:
    coord = NatureRemoCoordinator(hass, _mock_api(None, None), 60)
    assert await coord._async_update_data() == {}
    assert coord.devices == {}
    assert coord.aircons == {}


@pytest.mark.parametrize(
    "exc",
    [ClientError("boom"), TimeoutError(), ValueError("bad json")],
)
async def test_coordinator_update_failures(
    hass: HomeAssistant, exc: BaseException
) -> None:
    api = MagicMock()
    api.get_devices = AsyncMock(side_effect=exc)
    coord = NatureRemoCoordinator(hass, api, 60)
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()


def test_parse_smart_meter_units_and_missing_values() -> None:
    api = NatureRemoAPI("tok")
    parsed = api.parse_smart_meter_properties(
        [
            {"epc": "211", "val": "10"},
            {"epc": "225", "val": "1"},  # 0.1
            {"epc": "224", "val": "5"},
            {"epc": None},
        ]
    )
    assert parsed["buy_power"] == pytest.approx(5.0)
    assert parsed["sold_power"] == 0
    assert parsed["instant_power"] == 0


# ---------------------------------------------------------------------------
# F. Coordinator rate-limit, auth, and sparse payloads
# ---------------------------------------------------------------------------


async def test_coordinator_rate_limit_creates_issue_on_3rd_hit(
    hass: HomeAssistant,
) -> None:
    """A 429 fails the update; a repair issue is created on the 3rd
    consecutive 429, not the 1st or 2nd.  Mutant _rate_limit_hits = 1
    would open the issue one hit early."""
    from custom_components.nature_remo.api import NatureRemoRateLimitError

    api = MagicMock()
    api.get_devices = AsyncMock(side_effect=NatureRemoRateLimitError("rate"))
    api.get_appliances = AsyncMock(side_effect=NatureRemoRateLimitError("rate"))
    coord = NatureRemoCoordinator(hass, api, 60)

    # 1st hit: UpdateFailed, no issue
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()
    assert coord._rate_limit_hits == 1
    assert (
        ir.async_get(hass).async_get_issue(DOMAIN, "rate_limit") is None
    ), "issue must not exist after 1st hit"

    # 2nd hit: UpdateFailed, no issue yet
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()
    assert coord._rate_limit_hits == 2
    assert (
        ir.async_get(hass).async_get_issue(DOMAIN, "rate_limit") is None
    ), "issue must not exist after 2nd hit"

    # 3rd hit: UpdateFailed, issue created
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()
    assert coord._rate_limit_hits == 3
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "rate_limit")
    assert issue is not None, "repair issue must exist after 3rd hit"


async def test_coordinator_rate_limit_clears_on_recovery(
    hass: HomeAssistant,
) -> None:
    """After the 3rd 429 creates the issue, a successful poll clears it
    and resets the counter."""
    from custom_components.nature_remo.api import NatureRemoRateLimitError

    api = MagicMock()
    api.get_devices = AsyncMock(side_effect=NatureRemoRateLimitError("rate"))
    api.get_appliances = AsyncMock(side_effect=NatureRemoRateLimitError("rate"))
    coord = NatureRemoCoordinator(hass, api, 60)

    # 3 consecutive failures to trigger the issue
    for _ in range(3):
        with pytest.raises(UpdateFailed):
            await coord._async_update_data()
    assert ir.async_get(hass).async_get_issue(DOMAIN, "rate_limit") is not None

    # Now succeed
    api.get_devices = AsyncMock(return_value=[DEVICE_LIVING])
    api.get_appliances = AsyncMock(return_value=APPLIANCES)
    data = await coord._async_update_data()
    assert "ac1" in data
    assert (
        ir.async_get(hass).async_get_issue(DOMAIN, "rate_limit") is None
    ), "issue must be cleared after successful poll"
    assert coord._rate_limit_hits == 0


async def test_coordinator_auth_error_raises_config_entry_auth_failed(
    hass: HomeAssistant,
) -> None:
    """NatureRemoAuthError must raise ConfigEntryAuthFailed (exception type
    only; no message string assertion)."""
    from custom_components.nature_remo.api import NatureRemoAuthError
    from homeassistant.exceptions import ConfigEntryAuthFailed

    api = MagicMock()
    api.get_devices = AsyncMock(side_effect=NatureRemoAuthError("bad token"))
    api.get_appliances = AsyncMock(side_effect=NatureRemoAuthError("bad token"))
    coord = NatureRemoCoordinator(hass, api, 60)

    with pytest.raises(ConfigEntryAuthFailed):
        await coord._async_update_data()


async def test_coordinator_motion_created_at_with_trailing_z(
    hass: HomeAssistant,
) -> None:
    """A motion created_at ending in 'Z' must be parsed into last_motion as
    a timezone-aware datetime.  Mutants that replace 'Z' with 'z' or
    'XXZXX' would leave a bare Z and break ISO parsing."""
    device = {
        "id": "dev_z",
        "name": "Z-Motion",
        "firmware_version": "Remo/1.0.0",
        "newest_events": {
            "mo": {"created_at": "2026-12-03T00:00:00Z"},
        },
    }
    api = MagicMock()
    api.get_devices = AsyncMock(return_value=[device])
    api.get_appliances = AsyncMock(return_value=[])
    coord = NatureRemoCoordinator(hass, api, 60)
    data = await coord._async_update_data()
    assert "dev_z" in coord.motion_sensors
    last_motion = coord.motion_sensors["dev_z"]["last_motion"]
    assert last_motion is not None
    assert last_motion.tzinfo is not None, "last_motion must be timezone-aware"


async def test_coordinator_sparse_payload_no_crash(
    hass: HomeAssistant,
) -> None:
    """A payload that omits optional newest_events, signals, or smart_meter
    must not crash; devices/remotes still appear."""
    from custom_components.nature_remo.api import NatureRemoRateLimitError

    # Device with no newest_events at all
    device_no_events = {
        "id": "dev_sparse",
        "name": "Sparse",
        "firmware_version": "Remo/1.0.0",
    }
    # Appliance with no signals
    appliance_no_signals = {
        "id": "ac_sparse",
        "type": "AC",
        "nickname": "Sparse AC",
        "device": {"id": "dev_sparse", "name": "Sparse"},
    }
    # Appliance with no smart_meter
    appliance_no_meter = {
        "id": "sm_sparse",
        "type": "EL_SMART_METER",
        "nickname": "Sparse Meter",
        "device": {"id": "dev_sparse", "name": "Sparse"},
    }
    api = MagicMock()
    api.get_devices = AsyncMock(return_value=[device_no_events])
    api.get_appliances = AsyncMock(
        return_value=[appliance_no_signals, appliance_no_meter]
    )
    coord = NatureRemoCoordinator(hass, api, 60)
    data = await coord._async_update_data()
    assert "dev_sparse" in coord.devices
    assert "ac_sparse" in coord.aircons
    assert "sm_sparse" in coord.smart_meters


async def test_coordinator_appliance_without_device_info_still_loads(
    hass: HomeAssistant,
) -> None:
    """Remos can show up in the cloud without their hub details.  An appliance
    whose ``device`` key is missing, or sent as null, keeps working with a
    placeholder hub name, and the other appliances load as usual."""
    no_key = _appliance("ac_nokey", "AC", "No key AC")
    del no_key["device"]
    null_device = _appliance("ac_null", "AC", "Null device AC", device=None)
    healthy = _appliance("ac_ok", "AC", "Healthy AC")
    coord = NatureRemoCoordinator(
        hass, _mock_api([DEVICE_LIVING], [no_key, null_device, healthy]), 60
    )

    data = await coord._async_update_data()

    assert set(data) == {"ac_nokey", "ac_null", "ac_ok"}
    assert set(coord.aircons) == {"ac_nokey", "ac_null", "ac_ok"}
    for appliance_id in ("ac_nokey", "ac_null"):
        assert coord.aircons[appliance_id]["device"]["name"] == "No Name"
        assert coord.aircons[appliance_id]["device"]["device_id"] == ""
    assert coord.aircons["ac_ok"]["device"]["name"] == "Living"


async def test_coordinator_motion_time_is_read_as_utc(hass: HomeAssistant) -> None:
    """A ``Z`` timestamp from the cloud becomes the same instant, in UTC."""
    from datetime import UTC, datetime

    device = {
        "id": "dev_utc",
        "name": "Utc",
        "firmware_version": "Remo/1.0.0",
        "newest_events": {"mo": {"created_at": "2026-12-03T11:32:33Z"}},
    }
    coord = NatureRemoCoordinator(hass, _mock_api([device], []), 60)

    await coord._async_update_data()

    assert coord.motion_sensors["dev_utc"]["last_motion"] == datetime(
        2026, 12, 3, 11, 32, 33, tzinfo=UTC
    )


async def test_coordinator_appliance_hub_without_id_gets_empty_hub_id(
    hass: HomeAssistant,
) -> None:
    """A hub block with a name but no id loads, linked to no hub (empty id)."""
    appliance = _appliance(
        "ac_noid", "AC", "No hub id", device={"name": "Hub", "firmware_version": "x"}
    )
    coord = NatureRemoCoordinator(hass, _mock_api([], [appliance]), 60)

    await coord._async_update_data()

    assert coord.aircons["ac_noid"]["device"] == {
        "name": "Hub",
        "device_id": "",
        "firmware_version": "x",
    }


# ---------------------------------------------------------------------------
# G. Rate-limit retry_after from X-Rate-Limit-Reset header
# ---------------------------------------------------------------------------


async def test_coordinator_rate_limit_uses_reset_header(
    hass: HomeAssistant, freezer
) -> None:
    """When the 429 response includes X-Rate-Limit-Reset, the coordinator
    adjusts update_interval to wait until that time (capped at 15 min)."""
    from datetime import UTC, datetime, timedelta

    from custom_components.nature_remo.api import NatureRemoRateLimitError

    api = MagicMock()
    reset_future = datetime(2027, 1, 1, 0, 0, 0, tzinfo=UTC)
    api.get_devices = AsyncMock(
        side_effect=NatureRemoRateLimitError("rate", reset_time=reset_future)
    )
    api.get_appliances = AsyncMock(
        side_effect=NatureRemoRateLimitError("rate", reset_time=reset_future)
    )
    coord = NatureRemoCoordinator(hass, api, 60)

    with pytest.raises(UpdateFailed):
        await coord._async_update_data()

    assert coord.update_interval is not None
    # ~1 year away, should be capped at 900s
    assert coord.update_interval.total_seconds() == pytest.approx(900, abs=1)


async def test_coordinator_rate_limit_5_min_reset(
    hass: HomeAssistant, freezer
) -> None:
    """A reset ~10 min in the future produces ~600 s interval (not capped)."""
    from datetime import UTC, datetime, timedelta

    from custom_components.nature_remo.api import NatureRemoRateLimitError

    api = MagicMock()
    # Freeze at a known point, then set reset 10 min ahead
    freezer.move_to(datetime(2026, 12, 3, 6, 0, 0, tzinfo=UTC))
    reset_future = datetime(2026, 12, 3, 6, 10, 0, tzinfo=UTC)
    api.get_devices = AsyncMock(
        side_effect=NatureRemoRateLimitError("rate", reset_time=reset_future)
    )
    api.get_appliances = AsyncMock(
        side_effect=NatureRemoRateLimitError("rate", reset_time=reset_future)
    )
    coord = NatureRemoCoordinator(hass, api, 60)

    with pytest.raises(UpdateFailed):
        await coord._async_update_data()

    assert coord.update_interval is not None
    # Exactly 10 min = 600 s, should NOT be capped (cap is 15 min = 900s)
    assert coord.update_interval.total_seconds() == pytest.approx(600, abs=1)


async def test_coordinator_rate_limit_resets_to_default_on_success(
    hass: HomeAssistant, freezer
) -> None:
    """After a 429 adjusts the interval, a successful poll restores 60 s."""
    from datetime import UTC, datetime, timedelta

    from custom_components.nature_remo.api import NatureRemoRateLimitError

    api = MagicMock()
    # Freeze at a known point, then set reset 10 min ahead
    freezer.move_to(datetime(2026, 12, 3, 6, 0, 0, tzinfo=UTC))
    reset_future = datetime(2026, 12, 3, 6, 10, 0, tzinfo=UTC)
    api.get_devices = AsyncMock(
        side_effect=NatureRemoRateLimitError("rate", reset_time=reset_future)
    )
    api.get_appliances = AsyncMock(
        side_effect=NatureRemoRateLimitError("rate", reset_time=reset_future)
    )
    coord = NatureRemoCoordinator(hass, api, 60)

    with pytest.raises(UpdateFailed):
        await coord._async_update_data()
    assert coord.update_interval is not None
    assert coord.update_interval.total_seconds() == pytest.approx(600, abs=1)

    # Now succeed
    api.get_devices = AsyncMock(return_value=[DEVICE_LIVING])
    api.get_appliances = AsyncMock(return_value=APPLIANCES)
    await coord._async_update_data()
    assert coord.update_interval is not None
    assert coord.update_interval.total_seconds() == 60


async def test_coordinator_rate_limit_15_min_cap(hass: HomeAssistant) -> None:
    """When the reset header is far in the future (> 15 min), cap at 15 min."""
    from datetime import UTC, datetime, timedelta

    from custom_components.nature_remo.api import NatureRemoRateLimitError

    api = MagicMock()
    far_future = datetime.now(UTC) + timedelta(hours=2)
    api.get_devices = AsyncMock(
        side_effect=NatureRemoRateLimitError("rate", reset_time=far_future)
    )
    api.get_appliances = AsyncMock(
        side_effect=NatureRemoRateLimitError("rate", reset_time=far_future)
    )
    coord = NatureRemoCoordinator(hass, api, 60)

    with pytest.raises(UpdateFailed):
        await coord._async_update_data()

    assert coord.update_interval is not None
    assert coord.update_interval.total_seconds() == pytest.approx(900, abs=1)


async def test_coordinator_rate_limit_no_header_uses_default(
    hass: HomeAssistant,
) -> None:
    """When the 429 response has no X-Rate-Limit-Reset, the default 60 s
    interval is kept (backward-compatible)."""
    from custom_components.nature_remo.api import NatureRemoRateLimitError

    api = MagicMock()
    api.get_devices = AsyncMock(side_effect=NatureRemoRateLimitError("rate"))
    api.get_appliances = AsyncMock(side_effect=NatureRemoRateLimitError("rate"))
    coord = NatureRemoCoordinator(hass, api, 60)

    with pytest.raises(UpdateFailed):
        await coord._async_update_data()

    assert coord.update_interval is not None
    assert coord.update_interval.total_seconds() == 60
