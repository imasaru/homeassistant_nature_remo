# Mutmut api.py + local_api.py survivor sample — 2026-11-26 (seed 2026112615)

Branch `quality-scale-20261113`, tip `2ad0b92`. Drawn after the climate
retest (`docs/mutmut-survivor-rerun-20261126-efb2f79.md`): 1521 mutants,
1004 caught, 517 survived, score 66.0%. Climate (398 remaining) was left
out of this sample because it took all recent kills.

49 survivors: **all 9** remaining `local_api.py` survivors, plus **40 of
110** `api.py` survivors, `random.Random(2026112615)`. Diffs were taken
with `mutmut show`. No merge, no push, no live install. Production
source was not changed. No new tests (no real-gap behavior).

## Counts (reviewed)

- **real-gap: 0**
- **equivalent: 38** (including log-only changes, consistent with
  `docs/mutmut-api-survivors.md`)
- **out-of-contract: 11** (timeouts, plus #9 and #41 as noted below)

Hermes's own totals were 13 equivalent / 36 out-of-contract because it
filed log-only `_log_rate_limit` / `_LOGGER` mutants as out-of-contract.
The split below follows the earlier file docs (log-only = equivalent).
**Both agree there are 0 real gaps and no live user-visible bug.**

## Hermes vs review

Hermes (session `local-aa8e91c87539b09d…`, oneshot pid 901896) classified
the 49 diffs and wrote `/tmp/hermes-qs-20261126-pass3/` (SUMMARY.md,
sample-class.md, and an empty test-draft placeholder). It did not edit
the repo. After a long context-compression loop it did land the correct
headline: no real gaps, no tests drafted, no production bug.

Review corrections, none of which change the "no real gap" outcome:

- **#1** is equivalent because `rstrip("XX/XX")` is a character set that
  still includes `/`, so a trailing slash is still stripped — not merely
  because hosts "have no trailing X".
- **#9** (`get_last_signal` `//` vs `/`) is identical for GET 200
  (`200/100 == 2`) and 204 is handled *before* this check. It would
  differ for GET 201–299, which Remo does not return. Treated as
  out-of-contract, not a scenario test. Hermes called this equivalent
  looking only at 200.
- **#30** (`send_light_command` `status != 200` → `!= 201`) is equivalent
  on a 200 success: the mutant takes the error branch, logs a spurious
  error, then `_raise_for_status(200)` is a no-op and the JSON is still
  returned. Hermes had this right. An earlier "test-selection false
  survivor" reading was wrong.
- **#40** (`val` default `None`): `int(None)` raises `TypeError`, which
  the existing `except ValueError` does *not* catch. On recorded fixtures
  `val` is always present, so the path is unused. Left untested; not a
  scenario contract. Hermes claimed `int(None)` became `val = 0`.

## local_api.py (all 9)

| # | Mutant | Class | Reason |
|---|---|---|---|
| 1 | `_url` `rstrip("/")` → `rstrip("XX/XX")` | equivalent | `rstrip` takes a character set; `/` is still stripped, so `http://ip/` still becomes `http://ip/messages`. The trailing-slash contract is already locked by `test_local_ir_accepts_any_2xx_and_normalizes_host_slash`. |
| 2 | `__init__` `_timeout = None` | out-of-contract | Timeout policy; FakeSession is not time-bound |
| 3 | `__init__` `ClientTimeout(total=None)` | out-of-contract | same |
| 4 | `send_signal` `timeout=None` | out-of-contract | same |
| 5 | `send_signal` omits `timeout=` | out-of-contract | same |
| 6 | error text `[:200]` → `[:201]` | equivalent | Truncation length is not a user-visible oracle |
| 7 | `get_last_signal` `timeout=None` | out-of-contract | Timeout policy |
| 8 | `get_last_signal` omits `timeout=` | out-of-contract | same |
| 9 | `get_last_signal` `status // 100` → `/ 100` | out-of-contract | Identical for GET 200; 204 returns `None` before this check. Would differ only for GET 2xx other than 200, which Remo does not use. POST 201 is already locked on `send_signal`. |

## api.py (40 of 110)

| # | Mutant | Class | Reason |
|---|---|---|---|
| 10–21 | `_log_rate_limit` header names / args (12 mutants) | equivalent | Log-only; no state or wire change |
| 22 | `_raise_for_status` `NatureRemoRateLimitError(None)` | equivalent | Exception type is unchanged; message text is not an oracle |
| 23 | `_raise_for_status` `NatureRemoAuthError(None)` | equivalent | same |
| 24 | `_raise_for_status` log wording | equivalent | Log-only |
| 25–29 | `send_command_climate` log payload / wording (5) | equivalent | Log-only |
| 30 | `send_light_command` `status != 200` → `!= 201` | equivalent | On HTTP 200 the mutant only logs a spurious error; `_raise_for_status(200)` is a no-op and the JSON is still returned. Nature's recorded success is 200. |
| 31–37 | `send_light_command` log args / `ConnectionError(None)` (7) | equivalent | Logs or exception message text |
| 38 | `unit_power = 0` → `None` | equivalent | `unit_table.get(None, 1)` is still 1, same as the documented default for 0/`0x00` |
| 39 | `prop.get("epc") or 0` → `or 1` | equivalent | Recorded fixtures always include `epc`; both defaults are unused by the EPC switch |
| 40 | `prop.get("val", "0")` → `None` | equivalent | Recorded fixtures always include `val`. A missing key would `TypeError` (`int(None)` is not caught by `except ValueError`); not present in fixtures. |
| 41 | `unit_table.get(unit_power, 1)` → `get(..., None)` | out-of-contract | Only differs for a unit code *not* in the table (TypeError vs scale 1). Empty-payload and missing-EPC-225 tests use `unit_power` 0, which is in the table. SCENARIOS.md already treats unknown meter EPC as unit-test territory. Left untested on purpose. |
| 42–45 | `send_command_signal` error body / logs / `ConnectionError(None)` (4) | equivalent | Logs or exception message text |
| 46–48 | `async_get_user` timeout omitted / `None` / 15→16 (3) | out-of-contract | Timeout policy; FakeSession is not time-bound |
| 49 | `async_get_user` `"unexpected reply"` wording | equivalent | `test_async_get_user_unexpected_payload` already matches `"unexpected"` |

## Not done

No new scenario tests. api.py and local_api.py cached mutmut verdicts
were not reset. Climate survivors were not re-sampled this round.
