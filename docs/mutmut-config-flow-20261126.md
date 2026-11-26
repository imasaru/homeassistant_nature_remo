# Scoped mutmut on config_flow.py — 2026-11-26 19:07 JST / Asia/Tokyo

Branch `quality-scale-20261113`, tip then `84c83da`. Isolated run in
`/tmp/nature-remo-qs-cf-mutmut` so the climate/api/local_api caches that
record 1004/1521 = 66.0% were not touched. `setup.cfg` in the canonical
repo was not left modified.

`only_mutate = custom_components/nature_remo/config_flow.py`, tests
`tests/test_discovery.py` and `tests/test_config_flow.py`,
`mutate_only_covered_lines = true`.

## Score

| | First run (existing tests) | After the four new discovery tests |
|---|---|---|
| Mutants | 414 | 414 |
| Caught | 260 | **265** |
| Survived | 154 | **149** |
| Timeout / inconclusive | 0 / 0 | 0 / 0 |
| Score | 260/414 = 62.8% | **265/414 = 64.0%** |

A first attempt in the canonical `mutants/` directory generated no new
mutants (cached results were kept after a temporary `setup.cfg` change)
and was discarded. Climate/api/local meta hashes were unchanged.

## Discovery-path sample (38 survivors)

Reviewed every survived mutant in `_find_configured_remo`,
`async_apply_discovered_host`, and `async_step_zeroconf` (excluding
`async_step_zeroconf_confirm`).

Real gaps closed by new public-surface tests (production already
correct; five of the sampled survivors are now killed):

- `_find_configured_remo` `async_entries(DOMAIN)` → `None` would match
  another integration's options.
- `isinstance(value, str) and …` → `or` would treat the first string
  option (`local_protocol_*`) as a known Remo and overwrite it.
- Device identifier `&` → `|` would update a sibling appliance's stored
  host.
- Live `local_apis` `remo_id not in remo_ids` and `client.host != current`
  would retarget the wrong client.

Left as equivalent in this fixture:

- `in remo_ids or` → `and` still updates the matching client (both
  conjuncts are true).
- `updated = True` → `False`/`None` does not reload because a
  `MockConfigEntry` that was only `add_to_hass`'d is not `LOADED`.

Equivalent / out of contract (left):

- `async_step_zeroconf` `title_placeholders` key/case/None mutants
  (the confirm form's `description_placeholders` are already asserted).
- Log-message string mutants in `async_apply_discovered_host`.
- `current = str(options.get(...))` default-value mutants that are
  equivalent when the option key already holds a host.
- `device = None` / identifier lookup mutants that still update the
  live client via `client.host == current`.

The other 116 survivors (helpers, user/reauth/reconfigure, confirm
step) were not fully classified in this pass. Do not chase the score
further unless a mutant changes a user-visible oracle.

## Reset-push round — 2026-11-26 21:50–22:45 JST (branch `quality-scale-20261113`)

Runner: `/root/nr-mm.sh <tag> <modules…>` on ai-agent (fresh `git archive` copy in `/tmp/nr-mm-<tag>`, nice 19 + ionice idle, `--max-children 2`, all test files except `test_typing.py`). Scores below use the full suite, so config_flow differs from the two-file run above.

### Before (b84adbf, full suite)

| Module | Killed / total | Score |
|---|---|---|
| __init__ | 127/200 | 63.5% |
| config_flow | 269/414 | 65.0% |
| coordinator | 225/328 | 68.6% |
| diagnostics | 60/103 | 58.3% |
| entity | 20/21 | 95.2% |
| light | 100/195 | 51.3% |
| options_flow | 106/270 | 39.3% |
| remote | 68/129 | 52.7% |
| sensor | 117/161 | 72.7% |
| switch | 77/108 | 71.3% |
| **Total** | **1169/1929** | **60.6%** |

### After

Interim run at 8587b1e (stopped at 1085/1984 mutants): 880 killed / 205 survived of those tested (81%). The final run at d29cc75 (`/tmp/nr-mm-final`) and the climate/api/local_api run at aaddbac (`/tmp/nr-mm-core3`) were still going at the stop. Get the numbers with `python3 /root/nr-agg.py /tmp/nr-mm-<tag>/results.txt` once `run.log` ends with `DONE`. Last honest climate/api/local_api score is still 1004/1521 = 66.0% (narrower test selection).

### Real bugs found and fixed (red test first)

- `cd056ac` Saving options while the cloud was down (setup retry) erased every `local_protocol_*`.
- `40ab0ab` Two Remos with the same name shared one options field set.
- `3f31c26` `send_light_mode` let `NatureRemoConnectionError` escape raw instead of the translated `cannot_connect`.

### Survivors judged equivalent (why)

- Logging-only mutants (message text or arguments): nothing the user sees.
- `_mac_forms` colon join and dash replace: both sides also compare the bare-hex form.
- `_zeroconf_host` `host` vs `ip_address`: `ZeroconfServiceInfo.host` is `str(ip_address)`.
- `_attr_name` vs `translation_key` on motion, last-motion and sensors: the translation wins, and the fallback has the same text.
- `created_at.replace("Z", …)`: Python 3.11+ `fromisoformat` parses `Z`.
- `.get("signals", None)` and similar defaults: falsy either way.
- `async_add_entities(new, True→False/None)` on light: the light has no `async_update`.
- Oshirase switch device-info key mutants: the AC's Remo device already exists from the climate entity.
- options_flow `elif label in label_key_map`: voluptuous rejects unknown keys before the step.
- zeroconf confirm `raise_on_progress`: no other flow can hold the account id unfinished.
- `get("newest_events", None)`: out of contract, because Nature always sends `newest_events`.

### Still open / notes

- `power_command_missing` names the entity ("Fan") rather than "Living Fan" (has_entity_name). Minor, left as is.
- A cloud light reply with `"buttons": []` leaves no accepted modes, not even on. Behaviour unclear, left as is.
- Ruff: 23 findings left after the safe autofix (`45fab1b`), all manual or unsafe fixes (SIM, BLE001, C408, PYI034 and others).
