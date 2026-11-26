# Mutmut climate retest after the swing-contract tests — 2026-11-26 (JST / Asia/Tokyo)

Branch `quality-scale-20261113`, tip `efb2f79` (the public-surface still/swing
contract tests). No merge, no push, no live install. Production source was
unchanged; only tests and docs were added.

Climate survived verdicts (403) were reset and retested against the new
tests. api.py and local_api.py cached verdicts were left untouched.

The earlier pid-818915 run after `4156f1e` had been a cached no-op; the
honest post-4156f1e score is in `docs/mutmut-survivor-rerun-20261126-4156f1e.md`.

## Score

| | After 4156f1e (honest) | This rerun |
|---|---|---|
| Mutants | 1521 | 1521 |
| Caught | 999 | **1004** |
| Survived | 522 | **517** |
| Timeout / inconclusive | 0 / 0 | 0 / 0 |
| Score | 999/1521 = 65.7% | **1004/1521 = 66.0%** |

By file (killed / survived):

- climate.py: 771 / 398 (was 766 / 403; all 5 new kills are here)
- api.py: 188 / 110 (unchanged)
- local_api.py: 45 / 9 (unchanged)

## The five new kills

These are the contracts the swing tests were written to lock, not live bugs:

| Mutant | What it broke | Test that killed it |
|---|---|---|
| `_async_local_set` 70 (`swing=None`) | Local `set_swing_mode` would not post a real Fujitsu swing | `test_local_swing_still_and_swing_encode_off_and_vertical` |
| `_async_local_set` 76 (drop `swing=` argument) | Same; default Fujitsu swing is `off` | same |
| `_async_local_set` 80 (`_swing_to_protocol(None)`) | Always encode as `off` | same |
| `apply_remote_ir_state` 18 (`_swing_mode = None`) | A physical-remote swing frame would not show a swing | `test_physical_remote_swing_frames_map_off_and_swing` |
| `apply_remote_ir_state` 19 (`_swing_from_protocol(None)`) | Directed vanes would not map to HA `swing` | same |

No production bug was found or fixed.
