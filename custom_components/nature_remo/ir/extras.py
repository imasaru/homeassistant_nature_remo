"""Extra AR-RFF2J commands that Nature Remo's built-in AC appliance does not offer.

These are the commands the west room Xiao ESPHome controller (external component
"fujitsu_arrff2j") can send in addition to a plain climate state: high power,
fan only, mild dry, and horizontal / both-way louvre swing. They reuse the one
encoder in fujitsu_arrff2j.py (a port of that ESPHome component), so each frame
has a single definition. Pure Python: no Home Assistant imports.
"""
from __future__ import annotations

from . import fujitsu_arrff2j as f

EXTRA_HIGH_POWER = "high_power"
EXTRA_FAN_ONLY = "fan_only"
EXTRA_MILD_DRY = "mild_dry"
EXTRA_SWING_HORIZONTAL = "swing_horizontal"
EXTRA_SWING_BOTH = "swing_both"
EXTRAS = (
    EXTRA_HIGH_POWER,
    EXTRA_FAN_ONLY,
    EXTRA_MILD_DRY,
    EXTRA_SWING_HORIZONTAL,
    EXTRA_SWING_BOTH,
)

_SWING_FOR = {EXTRA_SWING_HORIZONTAL: "horizontal", EXTRA_SWING_BOTH: "both"}


class ExtraNotAvailable(ValueError):
    """The extra cannot be built from the current state (message is user facing)."""


def build_extra(
    key: str,
    *,
    mode: str | None,
    was_off: bool,
    temperature: float | None,
    fan: str,
    swing: str,
    oshirase: bool,
) -> list[int]:
    """Return the AEHA payload bytes for an extra command.

    mode is the protocol mode the AC is in now ("cool", "heat", "dry", "auto",
    "fan") or None when unknown/off; was_off says the AC is off, so a power-on
    flag is needed. fan and swing are protocol names.
    """
    if key == EXTRA_HIGH_POWER:
        if was_off:
            raise ExtraNotAvailable("High power is a toggle: turn the air conditioner on first.")
        return list(f.HYPER_FRAME)
    if key == EXTRA_FAN_ONLY:
        return f.encode_state(
            f.FujitsuState(
                mode=f.MODE_FAN,
                temperature=temperature,
                fan=fan,
                swing=swing,
                power_on=was_off,
                oshirase=oshirase,
            )
        )
    if key == EXTRA_MILD_DRY:
        # The ESPHome component sets the power-on flag when entering dry as well.
        return f.encode_state(
            f.FujitsuState(
                mode=f.MODE_DRY,
                power_on=was_off or mode != f.MODE_DRY,
                mild_dry=True,
                oshirase=oshirase,
            )
        )
    if key in _SWING_FOR:
        if was_off or mode in (None, f.MODE_DRY):
            raise ExtraNotAvailable(
                "Louvre direction can only be changed while cooling, heating, auto or fan only."
            )
        return f.encode_state(
            f.FujitsuState(
                mode=mode,
                temperature=temperature,
                fan=fan,
                swing=_SWING_FOR[key],
                oshirase=oshirase,
            )
        )
    raise ExtraNotAvailable(f"Unknown extra command: {key}")
