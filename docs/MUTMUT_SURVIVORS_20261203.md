# Mutmut survivors — 2026-12-03 (JST / Asia/Tokyo)

Full run on **a0b7b2c** (`fix: motion migration keeps object_id and user customizations`).
Current branch `quality-scale-20261113` is at **b074156** (docs-only merge of zeroconf discovery). Production climate/coordinator/api code is unchanged, so these verdicts still apply.

Source: `/tmp/nr-mm-full-20261203/results.txt` on ai-agent (3634 mutants, 1.12/s).

No push. No live Home Assistant install. This file is the plan for follow-up tests; production code is not changed unless a new test fails on the original (a real bug) — in that case the bug is reported, not fixed here.

## Score

| | Count | Rate |
|---|---:|---:|
| Mutants | 3634 | |
| Killed | 2704 | **74.4%** |
| Survived | 930 | 25.6% |
| Timeout / inconclusive | 0 / 0 | |

### By module (weakest first)

| Module | Killed | Survived | Total | Kill rate | Target after remaining batches |
|---|---:|---:|---:|---:|---|
| api | 190 | 108 | 298 | 63.8% | 75% raw; ~80% excluding accepted equivalents (32 of 108 are `_log_rate_limit`) |
| climate | 771 | 398 | 1169 | 66.0% | 75% |
| light | 146 | 61 | 207 | 70.5% | 80% |
| coordinator | 243 | 85 | 328 | 74.1% | 82% |
| binary_sensor | 36 | 12 | 48 | 75.0% | 85% |
| config_flow | 329 | 102 | 431 | 76.3% | 82% |
| switch | 83 | 25 | 108 | 76.9% | 85% |
| local_api | 45 | 9 | 54 | 83.3% | keep; only real behavior |
| `__init__` | 256 | 45 | 301 | 85.0% | keep; motion-migration leftovers later |
| sensor | 116 | 20 | 136 | 85.3% | keep |
| options_flow | 233 | 39 | 272 | 85.7% | 90% on real option-form contracts (batch 2) |
| diagnostics | 97 | 15 | 112 | 86.6% | keep |
| remote | 139 | 10 | 149 | 93.3% | keep |
| entity | 20 | 1 | 21 | 95.2% | keep |

Targets are goals, not a promise of 100%. Do not add tests only to raise the score. One public-surface contract test covers a behavior, not one test per mutant.

## Top survivor functions

| Survivors | Function | Batch |
|---:|---|---|
| 74 | `coordinator.NatureRemoCoordinator._async_update_data` | 1 |
| 59 | `climate.NatureRemoClimate.update_status` | 2 (sparse/external leftovers) |
| 47 | `climate._async_setup_entry` | 1 (poll default, poller registration) |
| 47 | `climate.NatureRemoClimate.async_set_hvac_mode` | 1 |
| 39 | `options_flow.NatureRemoOptionsFlowHandler.async_step_init` | 2 |
| 32 | `api.NatureRemoAPI._log_rate_limit` | accepted equivalent (see below) |
| 29 | `climate.NatureRemoClimate._async_local_set` | 1 |
| 27 | `climate.NatureRemoClimate.__init__` | accepted / late |
| 26 | `climate.LocalMessagePoller.async_poll` | 1 (skip/baseline logic only) |
| 26 | `climate.NatureRemoClimate.async_set_temperature` | 1 (thin; most already covered) |
| 23 | `climate.NatureRemoClimate._async_restore_local_state` | later |
| 22 | `api.NatureRemoAPI.send_command_climate` | 3 |
| 20 | `config_flow._async_apply_discovered_host` | 5 |
| 19 | `light.NatureRemoLight.async_turn_on` | 4 |
| 18 | `light.NatureRemoLight.update_status` | 4 |

## Sampling method

Scripts parsed `/tmp/nr-mm-full-20261203/results.txt` and diffed each surviving function against `__mutmut_orig` in `/tmp/nr-mm-full-20261203/mutants/`. All survivors were reviewed for the batch-1 functions above; the other top functions were systematically sampled (evenly spaced). Classification follows `docs/mutmut-climate-survivors.md` and `docs/mutmut-survivor-sample-20261126.md`: **real gap**, **equivalent**, or **out of contract**.

## Accepted equivalents and out-of-contract (do not chase)

| Group | Where | Reason |
|---|---|---|
| **`api.NatureRemoAPI._log_rate_limit` (32/32 survived)** | api | The helper only reads rate-limit headers and writes a log line. It does not change requests, backoff, or user-visible state. **Accept the whole function as equivalent.** Do **not** add `caplog` assertions just to kill these. User-visible rate-limit behavior (UpdateFailed, repair issue after 3 hits) lives in the coordinator and is batch 1. |
| Log wording, missing log args, `XX…XX` / case changes in log strings, `_LOGGER.info(None)` | many modules | No change to entity state or HTTP payloads. |
| `translation_domain` / `translation_key` / `translation_placeholders` | climate set_hvac/set_temperature, coordinator auth | i18n wiring. The service still raises; English fallback is not an oracle in this matrix. |
| `dict.get(key, default)` when recorded Nature payloads always include the key (`temp`/`vol`/`dir`/`mode`/`button` present in command responses used by tests) | `update_status`, some set_hvac defaults | Same branch on real payloads. **Exception:** if the test never *asserts* the value, a *wrong key* (`get("XXtempXX")`, `get(None)`) is a real gap — those are batch 1. |
| `_button = ""` vs `None` vs `"XXXX"` | set_temperature / local_set / set_hvac | Only `"power-off"` is special-cased. A non-empty dummy string is still not `"power-off"`. |
| `async_add_entities(new, True)` → `False` / `None` / omitted | climate setup | Entities still appear; "update before add" is not a user-visible contract. |
| `__init__` defaults overwritten by the first coordinator update (target 25 vs None, fan `"auto"` vs `"AUTO"`, empty-dict vs None on coordinator maps before the first poll) | climate / coordinator `__init__` | The user never sees the pre-update values. |
| Coordinator `DataUpdateCoordinator` `name=` string | coordinator `__init__` | Internal name only. |
| `UpdateFailed("…")` vs `UpdateFailed(None)` / wrapping `XX` / case | coordinator / api | Exception *type* and the failed update are what the user sees. Do not assert Japanese/English message text. |
| `_error_logged` / poller `_busy` True/False/None | `LocalMessagePoller.async_poll` | Log-once and overlapping-interval races; previously out of contract. |
| Options entry `title=""` vs `None` vs omitted vs `"XXXX"`; `step_id` string | options_flow | Options entries have no user-visible title. |
| `bool(options.get(poll_key, False))` vs `None` / omitted | options_flow default | `bool(None)` is `False`; same default. |
| Default display names (`"Unnamed"` / `"No Name"` / `"Unknown Device"`) when fixtures always send a name | coordinator / options | No nameless-device scenario in the matrix. |

## Real gaps worth killing (sampled)

### Climate HVAC / temperature / local set (batch 1)

- `async_set_hvac_mode` applies `temp` / `vol` / `dir` from the cloud response using the real keys. Survivors use `get(None)`, `get("XXtempXX")`, `get("TEMP")`, `get("vol")` replaced with `None`, `get("auto")`, `get("VOL")`, and the same for swing. Existing `test_cloud_set_hvac_mode_success` only asserts `hvac_mode is COOL` and that the API was awaited — it never checks target temperature, fan, or swing after the command.
- `_async_local_set`: `if new_temp is not None and new_mode != HVACMode.OFF` mutated to `or` would apply a temperature while turning off.
- Cloud-fallback payload keys: `operation_mode` / `button` mutated to `XX…XX`, `OPERATION_MODE`, `BUTTON`, or `button="XXXX"`.
- `_last_local_send = None` and `_has_local_state = False` after a successful local send would let an immediate cloud poll overwrite the local state.
- `_fan_mode` / `_swing_mode` forced to `None` after a successful local set.

`async_set_temperature` is already well covered (payload and target). Its remaining survivors are almost all i18n/log plus the `_button` equivalents above. Batch 1 should not invent temperature tests unless a public assertion is still missing.

### Climate setup / poll default (batch 1)

- **`OPT_LOCAL_POLL` default `False` → `True`** (`_async_setup_entry` mutmut_122). Local `/messages` polling must stay off until the user enables it.
- **Surprising test hole (not a production bug):** `test_local_polling_is_off_until_the_user_enables_it` already leaves the option *unset* (`_enable_local_fujitsu(..., poll=False)` only writes the poll option when `poll=True`). It then injects one IR frame and fires two intervals. If polling were wrongly on, the first interval would *baseline* that same frame and the second would see no change, so the climate state would stay `cool` / 24 °C and the test would still pass. The test must either assert that `/messages` is never called, or baseline one frame and then change to a *different* frame and show the climate does not follow it while poll is unset.
- `continue` → `break` when walking Remo devices / entities (mutmut_113, 123): a second AC (or a second Remo) can be skipped.
- `local_apis.get(remo_device_id)` / poller lookup replaced with `None` or `get(None)`; `runtime.local_pollers[id] = None` — the poller is never stored, so enabling poll does not actually poll.
- Sibling filter `and` → `or` when grouping ACs for one Remo poller.

### Coordinator update (batch 1)

- A 429 still fails the update (`UpdateFailed`); a repair issue named `rate_limit` is created on the **3rd** hit, not the 2nd. `__init__` survivor `_rate_limit_hits = 1` (vs 0) would open the issue one hit early. A later successful poll clears the issue.
- Auth failures still raise `ConfigEntryAuthFailed` (assert the exception type, not `translation_key`).
- `created_at` values ending in `Z` are parsed (`replace("Z", "+00:00")`) into `last_motion`. Survivors replace `"Z"` with `"z"` or `"XXZXX"`, which leaves a bare `Z` and can break ISO parsing.
- Optional keys: missing `newest_events`, `signals`, or `smart_meter` must not crash (`get(..., {})` / `[]` mutated to `None` / omitted, then `.get` on None).
- Structured record keys such as `appliance_id` must stay real keys (`XXappliance_idXX` is a gap if platforms read that field).

### Options flow (batch 2, not this job)

- `continue` → `break` while building per-device option fields (mutmut_71): later Remo devices disappear from the form.
- Entity selectors: `domain="sensor"` and `device_class="temperature"` / `"humidity"` dropped, set `None`, or uppercased (`TEMPERATURE`) — the picker would show the wrong entities.
- Selector config replaced with `None`; dropdown mode dropped.

### Later batches

- API `send_command_climate` / `send_light_command` / `_raise_for_status`: assert exception *types* and HTTP payloads, not log text or exception message strings.
- Light `async_turn_on` / `update_status`.
- config_flow discovery (`_async_apply_discovered_host`, `__mac_forms`).
- `__init__._async_migrate_motion_entity_domain` leftovers, binary_sensor, switch, diagnostics.

No production bug was confirmed while sampling. The poll-default and HVAC post-command gaps are weak tests around correct code.

## Batches (priority order)

| Batch | Scope | Hermes job | Report |
|---|---|---|---|
| **1** | Climate HVAC mode + temperature (post-command state), local-set fallback/hold, setup poll default + poller registration, coordinator update (rate-limit repair, auth, `Z` timestamps, optional keys) | `216-nature-remo-mutmut-batch1.md` (queued) | `docs/MUTMUT_SURVIVORS_20261203_BATCH1.md` |
| **2** | Options flow: all Remo devices stay on the form; temperature/humidity entity selectors keep `domain="sensor"` and lowercase device class | later | later |
| **3** | API command payloads and error *types* (`send_command_climate`, `send_light_command`, `_raise_for_status`). Still no caplog for `_log_rate_limit` | later | later |
| **4** | Light `async_turn_on` / `update_status` | later | later |
| **5** | config_flow discovery matching | later | later |
| **6** | Remaining real gaps only (binary_sensor, switch, motion migration, sparse `update_status` if still needed) | later | later |

## Batch 1 execution rules (for the queued job)

- Local branch only. Author commits as `ai-agent <ai-agent@muir.jp>`. **Do not push. Do not install on live Home Assistant. No messages.**
- Tests only. If a new test fails on unmutated code, stop, do not change production, do not commit a red suite, and describe the bug in the report.
- Work in `/mnt/projects/nature-remo-qs` on `quality-scale-20261113`. Use `/mnt/projects/nature-remo-qs-venv`.
- Add or extend public-surface tests (entity state, service results, HTTP payloads, repair issues). Prefer existing files: `tests/test_climate.py`, `tests/test_coordinator.py`, `tests/test_scenarios.py`. Add rows to `tests/SCENARIOS.md`.
- After tests pass: full `pytest`, then scoped mutmut via `REV=HEAD /root/nr-mm.sh 20261203-batch1 climate coordinator` (writes `/tmp/nr-mm-20261203-batch1/`). Compare the targeted functions' survivors to the lists in this plan.
- Never read `.env` or secret files.
