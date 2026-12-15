"""Native surface mapping of the AR-RFF2J extras on the Nature Remo climate entity.

fan_only HVAC mode, "hyper" fan mode, eco preset (= mild dry), swing off / vertical /
horizontal / both. The Remo local API is a mock; frames are decoded back and compared.
"""
from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.climate import ClimateEntityFeature, HVACMode
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.nature_remo.ir import fujitsu_arrff2j as f
from custom_components.nature_remo.local_api import NatureRemoLocalError

from .test_climate import _make_climate


def _frames(entity: Any) -> list[list[int]]:
    out = []
    for call in entity.local_api.send_signal.await_args_list:
        out.append(f._frames_from_timings(call.args[0]["data"])[0][2:])
    return out


def _local(hass: HomeAssistant, mode: HVACMode = HVACMode.COOL) -> Any:
    entity = _make_climate(hass, local=True)
    entity._hvac_mode = mode
    entity._button = ""
    entity._target_temperature = 24.0
    entity._fan_mode = "2"
    entity._swing_mode = "off"
    return entity


def test_surface_lists_and_features(hass: HomeAssistant) -> None:
    e = _local(hass)
    assert e.hvac_modes == [HVACMode.OFF, HVACMode.COOL, HVACMode.HEAT, HVACMode.DRY, HVACMode.AUTO, HVACMode.FAN_ONLY]
    assert e.fan_modes[-1] == "hyper" and "hyper" not in e._local_fan_names()
    assert e.swing_modes == ["off", "vertical", "horizontal", "both"]
    assert e.preset_modes == ["none", "eco"]
    assert ClimateEntityFeature.PRESET_MODE in e.supported_features
    assert int(e.supported_features) == 441  # 425 + PRESET_MODE (16)


def test_cloud_entity_is_untouched(hass: HomeAssistant) -> None:
    c = _make_climate(hass)
    assert c.preset_modes is None and c.preset_mode is None
    assert ClimateEntityFeature.PRESET_MODE not in c.supported_features
    assert "hyper" not in (c.fan_modes or [])
    assert HVACMode.FAN_ONLY not in c.hvac_modes
    assert c.swing_mode == c._swing_mode  # no legacy mapping on the cloud path


async def test_fan_only_mode_and_temperature_ignored(hass: HomeAssistant) -> None:
    e = _local(hass)
    await e.async_set_hvac_mode(HVACMode.FAN_ONLY)
    assert _frames(e)[-1][7] == 0xC0 and e.hvac_mode is HVACMode.FAN_ONLY
    e.local_api.send_signal.reset_mock()
    await e.async_set_temperature(temperature=20.0)  # nothing to send in fan only
    e.local_api.send_signal.assert_not_awaited()
    assert e.target_temperature == 24.0
    await e.async_set_fan_mode("4")
    assert _frames(e)[-1][7] == 0xC0


async def test_hyper_sends_toggle_only_and_never_sticks(hass: HomeAssistant) -> None:
    e = _local(hass)
    await e.async_set_fan_mode("hyper")
    assert _frames(e) == [list(f.HYPER_FRAME)]
    assert e.fan_mode == "4" and e.fan_mode != "hyper"  # highest level, like the Xiao
    assert e.hvac_mode is HVACMode.COOL
    # selecting it again fires again (it is a toggle)
    await e.async_set_fan_mode("hyper")
    assert _frames(e) == [list(f.HYPER_FRAME)] * 2


async def test_hyper_when_off_powers_on_first(hass: HomeAssistant) -> None:
    e = _local(hass)
    e._button = "power-off"
    with patch("custom_components.nature_remo.climate.asyncio.sleep", new=AsyncMock()) as sleep:
        await e.async_set_fan_mode("hyper")
    frames = _frames(e)
    assert len(frames) == 2 and frames[1] == list(f.HYPER_FRAME)
    st = f.decode_payload(frames[0])
    assert st is not None and st.mode == f.MODE_COOL and st.power_on
    sleep.assert_awaited_once()
    assert e.hvac_mode is HVACMode.COOL


async def test_hyper_errors_keep_state(hass: HomeAssistant) -> None:
    e = _local(hass)
    e.local_api.send_signal = AsyncMock(side_effect=NatureRemoLocalError("timeout"))
    with pytest.raises(HomeAssistantError):
        await e.async_set_fan_mode("hyper")
    assert e.fan_mode == "2"
    # off + unreachable Remo: the cloud fallback must not turn "hyper" into a power on
    e2 = _local(hass)
    e2._button = "power-off"
    e2.local_api.send_signal = AsyncMock(side_effect=NatureRemoLocalError("timeout"))
    e2._async_cloud_climate_command = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises(HomeAssistantError):
        await e2.async_set_fan_mode("hyper")


async def test_eco_preset_is_mild_dry_only_in_dry(hass: HomeAssistant) -> None:
    e = _local(hass)
    with pytest.raises(ServiceValidationError):
        await e.async_set_preset_mode("eco")
    e.local_api.send_signal.assert_not_awaited()
    await e.async_set_preset_mode("none")  # harmless outside dry
    e.local_api.send_signal.assert_not_awaited()
    await e.async_set_hvac_mode(HVACMode.DRY)
    assert e.preset_mode == "none" and not f.decode_payload(_frames(e)[-1]).mild_dry
    await e.async_set_preset_mode("eco")
    st = f.decode_payload(_frames(e)[-1])
    assert st.mode == f.MODE_DRY and st.mild_dry and not st.power_on
    assert e.preset_mode == "eco"
    await e.async_set_preset_mode("none")
    assert not f.decode_payload(_frames(e)[-1]).mild_dry and e.preset_mode == "none"
    await e.async_set_preset_mode("eco")
    await e.async_set_hvac_mode(HVACMode.COOL)  # leaving dry clears eco
    assert e.preset_mode == "none"
    await e.async_set_hvac_mode(HVACMode.DRY)
    assert e.preset_mode == "none" and not f.decode_payload(_frames(e)[-1]).mild_dry


async def test_swing_four_modes_and_legacy_names(hass: HomeAssistant) -> None:
    e = _local(hass)
    for name, bits in (("vertical", 0x08), ("horizontal", 0x04), ("both", 0x0C), ("off", 0x00)):
        await e.async_set_swing_mode(name)
        assert e.swing_mode == name and _frames(e)[-1][8] & 0x0C == bits
    # old values still map: still -> off, swing -> vertical (entity level; HA's service layer
    # only offers the new list)
    await e.async_set_swing_mode("swing")
    assert e.swing_mode == "vertical"
    await e.async_set_swing_mode("still")
    assert e.swing_mode == "off"
    e._swing_mode = "swing"  # restored / cloud value
    assert e.swing_mode == "vertical"
    e._swing_mode = "auto"
    assert e.swing_mode == "off"


async def test_swing_forced_off_in_dry(hass: HomeAssistant) -> None:
    e = _local(hass)
    await e.async_set_swing_mode("both")
    await e.async_set_hvac_mode(HVACMode.DRY)
    assert e.swing_mode == "off" and _frames(e)[-1][8] & 0x0C == 0
    with pytest.raises(ServiceValidationError):
        await e.async_set_swing_mode("vertical")
    await e.async_set_hvac_mode(HVACMode.COOL)
    assert e.swing_mode == "off"  # dry reset it


async def test_swing_extra_buttons_update_native_state(hass: HomeAssistant) -> None:
    e = _local(hass)
    await e.async_send_extra("swing_horizontal")
    assert e.swing_mode == "horizontal"
    await e.async_send_extra("swing_both")
    assert e.swing_mode == "both"


def test_remote_ir_fan_only_and_mild_dry_are_reflected(hass: HomeAssistant) -> None:
    e = _local(hass)
    e.apply_remote_ir_state(f.decode_payload(f.encode_state(f.FujitsuState(mode=f.MODE_FAN, temperature=24.0, fan="high", swing="both"))))  # type: ignore[arg-type]
    assert e.hvac_mode is HVACMode.FAN_ONLY and e.swing_mode == "both"
    e.apply_remote_ir_state(f.decode_payload(f.encode_state(f.FujitsuState(mode=f.MODE_DRY, mild_dry=True))))  # type: ignore[arg-type]
    assert e.hvac_mode is HVACMode.DRY and e.preset_mode == "eco"
    e.apply_remote_ir_state(f.decode_payload(f.encode_state(f.FujitsuState(mode=f.MODE_DRY))))  # type: ignore[arg-type]
    assert e.preset_mode == "none"


async def test_restore_keeps_eco_and_fan_only(hass: HomeAssistant) -> None:
    from types import SimpleNamespace

    e = _make_climate(hass, local=True)
    e.async_get_last_state = AsyncMock(  # type: ignore[method-assign]
        return_value=SimpleNamespace(state="dry", attributes={"preset_mode": "eco", "swing_mode": "off"})
    )
    await e._async_restore_local_state()
    assert e.preset_mode == "eco"
    e.async_get_last_state = AsyncMock(return_value=SimpleNamespace(state="fan_only", attributes={}))  # type: ignore[method-assign]
    await e._async_restore_local_state()
    assert e.hvac_mode is HVACMode.FAN_ONLY and e.preset_mode == "none"
