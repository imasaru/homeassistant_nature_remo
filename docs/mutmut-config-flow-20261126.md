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
