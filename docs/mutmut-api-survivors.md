# api.py mutmut survivors

149 survivors in `api.py` from the 704-survivor run after `4aac402`, grouped by behavior. One public-surface contract test covers each real gap. Equivalents are skipped with a reason.

Auto-tag: 51 log-only, 98 otherwise reviewed (most of `_log_rate_limit` is also log-only).

## Real behaviors

| Behavior | Why it is real | Test |
|---|---|---|
| Cloud climate / light / signal POSTs send `Authorization: Bearer <token>` | Header dict dropped, key mangled, or `headers=` omitted | `test_cloud_posts_send_authorization_bearer` |
| Success is HTTP 200 (Nature's recorded success) | `status != 200` mutated to `!= 201` treats 200 as failure | `test_set_temperature_fan_and_swing_via_services`, `test_light_turn_on_off_and_send_light_mode`, `test_remote_send_command_posts_signal_and_rejects_unknown` |
| Meter sensors use scale 1 when unit EPC 225 is absent | Default `0x00: 1` mutated to 2, or default `unit_power` 1 (0.1) | `test_default_meter_sensors_use_unit_one` |
| Coefficient, unit table, sold EPC 227, and ignored EPC 215 scale buy/sold | Wrong unit factor, `continue`→`break` on 215, `sold / factor`, EPC 227→228 | `test_smart_meter_scales_buy_and_sold_energy` |
| `GET /1/users/me` sends `Authorization: Bearer <token>` | Already tightened | `test_api.py` / config-flow setup (existing) |
| Milli-kWh unit 0x03 | `0x03: 0.001` → `1.001` | `test_parse_smart_meter_milli_unit_scale` (also covered by the unit-table loop) |

## Skipped: equivalent

| Group | Count (approx.) | Reason |
|---|---|---|
| `_log_rate_limit` (all of it) | 32 | Reads rate-limit headers only to log them; no state or service result depends on the log |
| Log wording, log arguments, `_raise_for_status` context string | 51 + leftovers | User-visible state is unchanged |
| Exception message `NatureRemoConnectionError(None)` / `str(None)` / `error_text = None` | ~10 | The exception type and the service failure are unchanged; message text is not an oracle |
| `unit_power = None` as a default | 1 | `unit_table.get(None, 1)` is still 1, same as the documented default 0/`0x00` |
| Initial `coefficient = 2` / `unit_power = 1` when EPC 211/225 are present | 2 | The loop overwrites the default before use in the full-payload test |

## Skipped: out of contract

| Group | Count (approx.) | Reason |
|---|---|---|
| `_async_get_user` timeout 15 vs 16 / `None` / omitted | 4 | Timeout policy; FakeSession is not time-bound |
| Unused EPC 215 branch when no 215 is in the payload | 1 (`215`→`216`) | Equivalent on fixtures without 215; the 215-present case is covered by the scale test (`continue` must not `break`) |

Do not add tests only to raise the mutation score.
