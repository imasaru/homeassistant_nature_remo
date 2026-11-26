# Mutmut rerun after 4156f1e — 2026-11-26 (JST / Asia/Tokyo)

Branch `quality-scale-20261113`, tip `4156f1e` (the seven public-surface
contract tests from `7a11e4a` and `4156f1e`). No merge, no push, no live
install. Source under test was unchanged.

The first `mutmut run` after those commits reused cached verdicts and
reported the old 969/552 in about a minute. Survived verdicts (exit
code 0) were reset and the 552 previous survivors were retested.

## Score

| | Previous (after 1f14290) | This rerun |
|---|---|---|
| Mutants | 1521 | 1521 |
| Caught | 969 | **999** |
| Survived | 552 | **522** |
| Timeout / inconclusive | 0 / 0 | 0 / 0 |
| Score | 969/1521 = 63.7% | **999/1521 = 65.7%** |

By file (killed / survived):

- climate.py: 766 / 403 (was 433 survived; all 30 new kills are here)
- api.py: 188 / 110 (unchanged)
- local_api.py: 45 / 9 (unchanged)

The 30 new kills are the contracts those tests were written to lock
(fan 2, fallback None, poller baseline, physical-remote auto fan,
cloud `dir`, temperature-only `operation_mode`). No production bug
was found or fixed.
