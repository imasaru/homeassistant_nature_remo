"""Extra AC commands (high power, fan only, mild dry, swing): payloads and entities.

No live IR: the Remo local API is a mock and every payload is compared with frames
produced by the west room Xiao ESPHome component's own C++ (tests/data golden file).
"""
from __future__ import annotations

import pathlib
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.climate import HVACMode
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.nature_remo import button as button_platform
from custom_components.nature_remo.const import (
    LOCAL_PROTOCOL_FUJITSU_ARRFF2J,
    OPT_LOCAL_PROTOCOL,
)
from custom_components.nature_remo.coordinator import NatureRemoCoordinator
from custom_components.nature_remo.ir import extras as ex
from custom_components.nature_remo.ir import fujitsu_arrff2j as f
from custom_components.nature_remo.local_api import NatureRemoLocalError

from .test_climate import _make_climate
from .test_coordinator import APPLIANCES, DEVICE_LIVING, _mock_api

GOLDEN = pathlib.Path(__file__).parent / "data" / "xiao_arrff2j_golden.txt"


def _golden_cases() -> list[tuple[str, list[int]]]:
    cases = []
    for line in GOLDEN.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        left, payload = line.split(" | ")
        cases.append((left, [int(x, 16) for x in payload.split()]))
    return cases


@pytest.mark.parametrize("left,want", _golden_cases())
def test_encoder_matches_xiao_component(left: str, want: list[int]) -> None:
    mode, temp, fan, swing, eco, osh, pon, lm = left.split()
    state = f.FujitsuState(
        mode=f.MODE_FAN if mode == "fan" else mode,
        temperature=float(temp),
        fan=fan,
        swing=swing,
        # the Xiao also sets the power-on flag when entering dry
        power_on=bool(int(pon)) or (mode == "dry" and lm == "0"),
        mild_dry=bool(int(eco)) and mode == "dry",
        oshirase=bool(int(osh)),
    )
    assert f.encode_state(state) == want


def test_xiao_debug_button_frames() -> None:
    """Literal frames from the Xiao's own debug buttons (xiao-ir-ac-controller.yaml)."""
    heat = [0x00, 0x08, 0x08, 0x7F, 0xD0, 0x82, 0x2E, 0x20, 0, 0, 0, 0, 0, 0x48, 0xE0, 0x74]
    assert f.checksum(heat) == 0x74
    assert f.encode_state(f.FujitsuState(mode="off")) == [0x00, 0x08, 0x08, 0x40, 0xBF]
    assert ex.build_extra(
        ex.EXTRA_HIGH_POWER, mode="cool", was_off=False, temperature=22.5, fan="auto", swing="off", oshirase=False
    ) == [0x00, 0x08, 0x08, 0x9C, 0x63]


def _b(key: str, **kw: Any) -> list[int]:
    args: dict[str, Any] = dict(mode="cool", was_off=False, temperature=24.0, fan="low", swing="off", oshirase=False)
    args.update(kw)
    return ex.build_extra(key, **args)


def test_fan_only_uses_current_temp_fan_swing() -> None:
    p = _b(ex.EXTRA_FAN_ONLY, swing="vertical")
    assert p[7] == 0xC0 and p[8] == (0x80 | 0x08) and p[6] & 0x80 == 0
    assert f.checksum(p) == p[15]
    assert _b(ex.EXTRA_FAN_ONLY, was_off=True)[6] & 0x80


def test_mild_dry_footer_and_power_flag() -> None:
    p = _b(ex.EXTRA_MILD_DRY, mode="dry")
    assert p[7] == 0xA0 and p[14] == 0xA0 and p[6] == 0x1E
    assert _b(ex.EXTRA_MILD_DRY, mode="heat")[6] == 0x9E  # entering dry
    assert _b(ex.EXTRA_MILD_DRY, mode=None, was_off=True)[6] == 0x9E


def test_swing_extras_keep_state_and_refuse_when_off_or_dry() -> None:
    h = _b(ex.EXTRA_SWING_HORIZONTAL, mode="heat")
    b = _b(ex.EXTRA_SWING_BOTH, mode="heat")
    assert h[7] == b[7] == 0x20 and h[8] == 0x80 | 0x04 and b[8] == 0x80 | 0x0C
    for key in (ex.EXTRA_SWING_HORIZONTAL, ex.EXTRA_SWING_BOTH):
        with pytest.raises(ex.ExtraNotAvailable):
            _b(key, was_off=True, mode=None)
        with pytest.raises(ex.ExtraNotAvailable):
            _b(key, mode="dry")


def test_high_power_refused_when_off_and_unknown_key() -> None:
    with pytest.raises(ex.ExtraNotAvailable):
        _b(ex.EXTRA_HIGH_POWER, was_off=True, mode=None)
    with pytest.raises(ex.ExtraNotAvailable):
        _b("nope")


def test_decoder_still_ignores_fan_only_frames() -> None:
    """Receiving a fan-only frame must not change the climate state (unchanged behaviour)."""
    p = _b(ex.EXTRA_FAN_ONLY)
    assert f.decode_payload(p) is None


def _sent(entity: Any) -> dict[str, Any]:
    return entity.local_api.send_signal.await_args.args[0]


def _local(hass: HomeAssistant, mode: HVACMode = HVACMode.HEAT) -> Any:
    entity = _make_climate(hass, local=True)
    entity._hvac_mode = mode
    entity._button = ""
    entity._target_temperature = 23.0
    entity._fan_mode = "2"
    entity._swing_mode = "still"
    return entity


async def test_climate_send_extra_fan_only_then_normal_command_clears(hass: HomeAssistant) -> None:
    entity = _local(hass)
    await entity.async_send_extra(ex.EXTRA_FAN_ONLY)
    want = ex.build_extra(
        ex.EXTRA_FAN_ONLY, mode="heat", was_off=False, temperature=23.0,
        fan=entity._fan_to_protocol("2"), swing="off", oshirase=False,
    )
    assert _sent(entity) == f.to_remo_signal(want)
    attrs = entity.extra_state_attributes
    assert attrs["last_extra"] == "fan_only" and attrs["extra_mode"] == "fan_only"
    assert entity.hvac_mode is HVACMode.HEAT  # climate entity does not model fan only
    # swing while in fan-only keeps the fan-only mode byte
    await entity.async_send_extra(ex.EXTRA_SWING_BOTH)
    frame = f._frames_from_timings(_sent(entity)["data"])[0][2:]
    assert frame[7] == 0xC0 and frame[8] & 0x0C == 0x0C and f.checksum(frame) == frame[15]
    # a normal climate command replaces the extra mode
    await entity.async_set_temperature(temperature=24.0)
    assert "extra_mode" not in entity.extra_state_attributes


async def test_climate_send_extra_mild_dry_sets_dry(hass: HomeAssistant) -> None:
    entity = _local(hass)
    await entity.async_send_extra(ex.EXTRA_MILD_DRY)
    assert entity.hvac_mode is HVACMode.DRY and entity.extra_state_attributes["extra_mode"] == "mild_dry"
    st = f.decode_remo_signal(_sent(entity))
    assert st is not None and st.mode == "dry" and st.mild_dry and st.power_on  # entering dry


async def test_climate_send_extra_high_power_and_off_guard(hass: HomeAssistant) -> None:
    entity = _local(hass)
    await entity.async_send_extra(ex.EXTRA_HIGH_POWER)
    assert _sent(entity) == f.to_remo_signal(list(f.HYPER_FRAME))
    assert entity.hvac_mode is HVACMode.HEAT
    entity._button = "power-off"
    entity.local_api.send_signal.reset_mock()
    with pytest.raises(ServiceValidationError):
        await entity.async_send_extra(ex.EXTRA_HIGH_POWER)
    entity.local_api.send_signal.assert_not_awaited()


async def test_climate_send_extra_when_off_turns_on_with_power_flag(hass: HomeAssistant) -> None:
    entity = _local(hass)
    entity._button = "power-off"
    await entity.async_send_extra(ex.EXTRA_FAN_ONLY)
    payload = f.encode_state(f.FujitsuState(mode=f.MODE_FAN, temperature=23.0, fan=entity._fan_to_protocol("2"), power_on=True))
    assert _sent(entity) == f.to_remo_signal(payload)
    assert entity.hvac_mode is HVACMode.HEAT  # shown as the last mode, extra_mode says fan_only


async def test_climate_send_extra_errors(hass: HomeAssistant) -> None:
    cloud = _make_climate(hass, local=False)
    with pytest.raises(HomeAssistantError):
        await cloud.async_send_extra(ex.EXTRA_FAN_ONLY)
    entity = _local(hass)
    entity.local_api.send_signal = AsyncMock(side_effect=NatureRemoLocalError("timeout"))
    with pytest.raises(HomeAssistantError):
        await entity.async_send_extra(ex.EXTRA_FAN_ONLY)
    assert entity._last_local_error and "extra_mode" not in entity.extra_state_attributes


async def test_existing_local_attributes_unchanged(hass: HomeAssistant) -> None:
    attrs = _local(hass).extra_state_attributes
    assert set(attrs) == {"local_protocol", "local_host", "last_command_path", "last_local_error", "last_remote_ir", "oshirase"}


async def test_button_platform_adds_five_buttons_only_for_local_fujitsu(hass: HomeAssistant) -> None:
    coord = NatureRemoCoordinator(hass, _mock_api([DEVICE_LIVING], APPLIANCES), 60)
    await coord._async_update_data()
    added: list[Any] = []
    entry = SimpleNamespace(
        entry_id="entry-1", options={}, runtime_data=SimpleNamespace(coordinator=coord), async_on_unload=MagicMock()
    )
    await button_platform.async_setup_entry(hass, entry, lambda ents, update=False: added.extend(ents))  # type: ignore[arg-type]
    assert added == []
    ac_id = next(iter(coord.aircons))
    entry.options = {OPT_LOCAL_PROTOCOL.format(appliance_id=ac_id): LOCAL_PROTOCOL_FUJITSU_ARRFF2J}
    await button_platform.async_setup_entry(hass, entry, lambda ents, update=False: added.extend(ents))  # type: ignore[arg-type]
    assert sorted(b._key for b in added) == sorted(ex.EXTRAS)
    assert len({b.unique_id for b in added}) == 5
    assert {b.translation_key for b in added} == set(ex.EXTRAS)
    await coord.async_shutdown()


async def test_button_press_routes_to_climate(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> None:
    appliance = {"appliance_id": "ac1", "device": {"device_id": "dev1", "name": "Living"}}
    btn = button_platform.NatureRemoExtraButton(appliance, ex.EXTRA_MILD_DRY)
    btn.hass = hass
    climate = SimpleNamespace(async_send_extra=AsyncMock())
    reg = MagicMock()
    reg.async_get_entity_id.return_value = "climate.x"
    monkeypatch.setattr(button_platform.er, "async_get", lambda _h: reg)
    hass.data["climate"] = SimpleNamespace(get_entity=lambda eid: climate if eid == "climate.x" else None)
    await btn.async_press()
    climate.async_send_extra.assert_awaited_once_with("mild_dry")
    reg.async_get_entity_id.assert_called_with("climate", "nature_remo", "nature_remo_climate_ac1")
    hass.data["climate"] = SimpleNamespace(get_entity=lambda eid: None)
    with pytest.raises(HomeAssistantError):
        await btn.async_press()
