# climate.py mutmut survivors

Source list: 545 survivors in `climate.py` from the 704-survivor run after `4aac402` (see `docs/mutmut-survivor-sample-20261126.md` for the 60-row sample). This file groups **all** of them by the behavior they touch. One public-surface contract test covers each real behavior (not one test per mutant). Equivalents and out-of-contract mutants are skipped with a reason.

Counts below are from that original 545, including mutants that later tests should now catch. A full mutmut rerun after `api.py` and `local_api.py` will produce a new score.

Auto-tag of the 545: 153 log-only, 61 i18n, 331 otherwise reviewed and grouped below.

## Real behaviors (one contract test each)

| Behavior | Why it is real | Test |
|---|---|---|
| Local IR is used when a protocol and IP are configured | `local_protocol=None` / `local_api=None` forces cloud | `test_local_ir_success_does_not_call_cloud` |
| Turning on from off sets the Fujitsu power-on bit | `power_on=None` or the kwarg omitted | `test_local_turn_on_from_off_sets_power_on_bit`, `test_climate_turn_on_and_off_use_local_ir` |
| `climate.set_temperature` honors `hvac_mode` | `kwargs.get(None)` drops the mode | `test_local_set_temperature_can_include_hvac_mode` |
| Fan and swing are sent and kept when temperature changes | `new_fan`/`new_swing` forced `None` or inverted; IR kwargs dropped | `test_local_fan_and_swing_are_sent_and_preserved` |
| Switching heat 16 °C to cool raises the target to 18 °C | Cool floor is `COOL_MIN`; inverted/`and False` uses 16 | `test_switching_heat_sixteen_to_cool_clamps_to_eighteen` |
| Heat may be set to 16 °C | Always-`COOL_MIN` (`or True` / `!= COOL`) would raise it to 18 | same test (heat 16 asserted before the switch) |
| `climate.turn_on` / `turn_off` use local IR | `if not self.is_local` inverted calls the cloud path | `test_climate_turn_on_and_off_use_local_ir` |
| Oshirase is in the posted IR frame | `oshirase=None` drops footer bit 0x40 | `test_oshirase_is_encoded_in_the_local_ir_frame` |
| A local send is not overwritten by an immediate cloud poll | `_last_local_send=None` or `_has_local_state` falsy | `test_local_send_is_held_against_an_immediate_cloud_poll` |
| Cloud fallback off posts `button=power-off` and records the local error | Key/value mangled, payload `None`, or `str(None)` | `test_local_off_fallback_posts_power_off_button` |
| Cloud fallback on posts `temperature` / `operation_mode` | Key mangled to `TEMPERATURE` / `XXoperation_modeXX` | `test_local_ir_failure_falls_back_to_cloud`, `test_set_temperature_fan_and_swing_via_services` |
| Physical remote: first `/messages` is a baseline, the next new frame applies | Poller / `apply_remote_ir_state` (`!= DRY` inverted, etc.) | `test_physical_remote_press_updates_climate_after_baseline` |
| Local polling stays off until the user enables it | Option default `True` or the `if not poll` test inverted | `test_local_polling_is_off_until_the_user_enables_it` |
| `remo_device_id` is required for the poller | `__init__` / setup use `None` or a wrong key | `test_physical_remote_press_updates_climate_after_baseline` |
| Two ACs on one Remo both appear | `continue` → `break` in setup stops after the first | `test_two_aircons_on_one_remo_are_both_set_up` |
| `hvac_modes` includes `auto` when the range does | `HVACMode.AUTO` appended as `None` | `test_set_temperature_fan_and_swing_via_services` |
| Restored `fan_mode` / `swing_mode` | `attrs.get(None)` skips them | `test_restore_local_state` |
| Named fan sort order | `"mid"` / `"low"` / `"high"` dropped from the sort list | `test_fan_and_swing_protocol_helpers` |
| Room temperature follows the Remo | `events` / `te` ignored | `test_device_room_temperature_updates_on_poll` |
| Room temperature follows a configured external sensor | External lookup dropped or inverted | `test_climate_room_temperature_follows_the_remo_then_an_external_sensor` |

## Skipped: equivalent

| Group | Count (approx.) | Reason |
|---|---|---|
| Log wording, log arguments, `XX…XX` in log strings, missing log format args | 153 tagged, plus a few review leftovers (`self._attr_name` / `local_api.host` only in `_LOGGER`) | User-visible state and HTTP payloads are unchanged |
| `was_off and hvac_mode is None` → `or` | 1 | When `new_mode` is OFF and `hvac_mode` is None, the current mode is already OFF, so `was_off` is always True |
| `__init__` defaults (`target` 25 vs 26, fan/swing `"auto"` vs `None`, path/error/send `None` vs `""`) | ~8 | The first coordinator update overwrites them before a user sees the entity |
| `dict.get(key, {})` vs `None` / omitted when the key is present, or both defaults are falsy (`blow`, `events`, missing `updated_at` already in `sorted(items())`) | ~10 | Same branch is taken on recorded Nature payloads |
| `_cloud_names` `get(key, []) or []` vs `get(key, None) or []` | 2 | Both yield `[]` when missing |
| `_error_logged` True/False/None | ~3 | Only whether a poll warning is emitted once or again; no state change |
| `async_add_entities(new, True)` → `False` / `None` | ~3 | Entities still appear; "update before add" is not a user-visible contract |
| `_last_local_error = ""` vs `None` at init or only in a log | leftover | Before a failed send there is no error either way; success now asserts `is None` |
| `//` vs string/case in names used only as log text | leftover | Not shown in the state machine |

## Skipped: out of contract

| Group | Count (approx.) | Reason |
|---|---|---|
| `translation_domain` / `translation_key` / `translation_placeholders` | 61 | i18n wiring; service still raises and the English fallback is not an oracle in this matrix |
| Missing optional cloud keys (`temp`/`vol`/`dir`/`mode`/`button` defaults) | ~15 in `update_status` | Recorded Nature payloads always include these keys |
| Default timeout / `ClientTimeout` (none in climate itself) | 0 here | See `local_api.py` |
| Overlapping poller `_busy` races | 2 | Not a matrix row; would need concurrent interval fires |
| External humidity / entry_id `None` when no external humidity is configured | few | No user-facing humidity-from-external scenario is enabled in the recorded fixtures |

Do not add tests only to raise the mutation score.
