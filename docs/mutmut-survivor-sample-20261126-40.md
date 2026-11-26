# Mutmut 40-survivor sample — 2026-11-26 (seed 2026112612)

Branch `quality-scale-20261113`. Drawn from the post-pass rerun list
(1521 mutants, 969 caught, 552 survived, score 63.7%). 40 of 552,
new seed `2026112612` (34 climate / 5 api / 1 local_api).

Hermes (ai-agent profile, local Ornith) classified the sample and
drafted tests under `/tmp/hermes-qs-20261126/`. The drafts were
reviewed and two of them were corrected before landing (see below).
Source was not changed.

## Counts

Reviewed counts (the Hermes table called #6 equivalent, but its
totals also listed #6 under out-of-contract; the table is the
source of truth):

- **real-gap: 4** (#11, #23, #29, #31) — 10% of the sample, ~55 of 552 if the rate holds
- **out-of-contract: 10** (#1, #2, #7, #16, #17, #22, #33, #34, #35, #38)
- **equivalent: 26** (#3–#6, #8–#10, #12–#15, #18–#21, #24–#28, #30, #32, #36, #37, #39, #40)

The four real gaps are missing-test contracts, not live bugs. A
source hunt of climate.py mapping / None-leakage paths found no live
bug of that class. Closest near-miss (not drafted): `_swing_from_protocol`
maps local-IR "horizontal"/"vertical"/"both" onto the last named
level (e.g. `swing`) because the cloud dir surface is still/swing.

## Real gaps closed by tests

| # | Mutant | User-visible contract | Test |
|---|--------|------------------------|------|
| 11 | `_baseline_done = True` at poller init | The first local `/messages` frame is a baseline, even if it differs from the cloud AC | `test_physical_remote_baseline_frame_is_not_applied_as_press` |
| 23 | `_fan_from_protocol` auto → first named level | A physical-remote auto fan frame shows as `auto`, not `1` | `test_physical_remote_auto_fan_shows_as_auto` |
| 29 | `async_set_hvac_mode` reads `XXdirXX` | After a cloud set-hvac, swing comes from the response `dir` (fixture `still`), not `auto` | `test_cloud_set_hvac_mode_keeps_swing_from_response_dir` |
| 31 | `async_set_temperature` drops `operation_mode` | A temperature-only cloud POST still carries `operation_mode=warm` when the AC is heat | `test_cloud_set_temperature_only_preserves_operation_mode` |

## Review notes on the Hermes drafts

- **#11 draft did not catch the mutant.** It baselined a cool frame that already matched the cloud state, then applied heat on the second poll — the same visible outcome with or without a skipped baseline. The landed test uses a *heat* first frame against a cool cloud AC, then a *different* heat-22 frame as the real press.
- **#23 draft did not catch the mutant.** Baseline and "press" were the same auto/cool/24 signal, so the poller skipped the second frame (`raw == _last_raw`). The landed test baselines a medium-fan frame, then applies auto.
- **#31 draft only asserted HA state.** `async_set_temperature` does not refresh HVAC mode from the cloud response, so a dropped `operation_mode` would not flip the entity to cool. The landed test asserts the temperature POST itself carries `operation_mode=warm`.
- Cloud drafts were missing `install_session(...)`. Added.

Full per-mutant table: see Hermes output `sample-40-class.md` (session local-179ed98914f91351…).
