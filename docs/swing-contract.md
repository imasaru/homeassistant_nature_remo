# Swing contract — Fujitsu AR-RFF2J

This is the intended many-to-one mapping between Fujitsu IR swing values and
the Home Assistant / Nature cloud `dir` surface. It is **not** a live
user-visible bug. Locked by the public-surface tests named below; production
source was not changed.

Functions in `custom_components/nature_remo/climate.py`:

- `_swing_to_protocol(name)` — HA swing option → Fujitsu key
- `_swing_from_protocol(swing)` — Fujitsu key → HA swing option
- `_local_swing_names()` — the Living AC `dir` range: `auto`, `still`, `swing`

Protocol bytes (`SWING_BYTES` in `fujitsu_arrff2j.py`):
`off=0x00`, `horizontal=0x04`, `vertical=0x08`, `both=0x0C`.

## Decode (physical remote / polled frame → HA `swing_mode`)

Fujitsu reports four values; the HA/cloud `dir` surface only offers
`auto` / `still` / `swing`, so the collapse is many-to-one:

| Fujitsu (protocol) | HA `swing_mode` shown |
|---|---|
| `off` | `still` |
| `horizontal` | `swing` |
| `vertical` | `swing` |
| `both` | `swing` |

## Encode (HA `set_swing_mode` → posted Fujitsu frame)

| HA `swing_mode` | Posted Fujitsu key (byte) |
|---|---|
| `still` | `off` (`0x00`) |
| `swing` | `vertical` (`0x08`) — a moving-vane flag |
| `auto`, `None`, or empty | `off` (`0x00`) |

Setting HA `swing` always posts `vertical`, never `horizontal` or `both`.
A previously received horizontal/both frame is therefore not reproduced on
the next local send; the vane stays "moving" as `vertical`. That is the
intended encode rule already stated on `_swing_to_protocol` ("anything
without 'swing' … is sent as swing off"; a name containing "swing" is sent
as `vertical`).

## Verdict: intended contract, not a live bug

This is a lossy but correct projection forced by the constrained surface.
It is not a user-visible defect because neither failure mode occurs:

- `off` is **never** shown as `swing` — `off` → `still` (vane not moving).
- A directed vane (`horizontal` / `vertical` / `both`) is **never** shown as
  `still` — all three → `swing` (the only label meaning "the vane is doing
  something").

The user cannot distinguish horizontal from vertical from both, because the
HA surface has no name for that distinction. Do not change production source
to make the mapping finer-grained without adding HA/cloud swing options first.

## Tests

In `tests/test_scenarios.py` (see also `tests/SCENARIOS.md`):

- `test_physical_remote_swing_frames_map_off_and_swing` — real poller path:
  baseline a still/off cool frame (not applied as a press), then apply
  distinct physical-remote frames for off, horizontal, vertical, and both;
  the entity shows `still` / `swing` / `swing` / `swing` with
  `last_command_path == "remote_ir"`.
- `test_local_swing_still_and_swing_encode_off_and_vertical` — real service
  path: `set_swing_mode still` posts a frame decoding to Fujitsu `off`;
  `set_swing_mode swing` posts a frame decoding to Fujitsu `vertical`
  (never `auto` / `None`).

## Known edge (not tested, not a bug in recorded fixtures)

If a device's `dir` range contained **no** "swing" option,
`_swing_from_protocol` falls back to `names[-1]` for every directed value
(e.g. all → `auto`). That would show a moving vane as `auto`. The Living AC
fixture always includes "swing" in its cool `dir`, so no enabled scenario
hits this. Left untested on purpose.
