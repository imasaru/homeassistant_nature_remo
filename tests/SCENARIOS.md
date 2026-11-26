# Coverage matrix: what a user does, and how we check it

Tests in `test_scenarios.py`, `test_dynamic_devices.py`, `test_entity_ids.py`,
and `test_discovery.py` drive Home Assistant's public surface (config flow,
`hass.services.async_call`, the state machine, device/entity/issue registries).
The Nature cloud and Remo local HTTP APIs are faked at the session boundary
only (`tests/http_boundary.py`, recorded payloads). Existing unit tests that
patch internals stay; new scenario tests must not.

Each row is one user story. The oracle is what the user sees: an HA state,
a service result, a repair issue, or a registry entity_id.

| Story | Given | When | Then (oracle) | Coverage | Test |
|---|---|---|---|---|---|
| Add a Nature account | Valid token, one Remo with Living AC, sensors, a light, a TV, a meter | User pastes the token in the config flow | Config entry is created; climate is `cool` at 24 °C; living temperature is `22.5`; friendly names include the device name | happy | `test_user_adds_account_and_sees_climate_and_sensors` |
| Rejected token | Cloud `GET /1/users/me` returns 401 | User pastes a bad token | Flow stays on the form with an error; no config entry is created | negative | `test_rejected_token_does_not_create_entry` |
| Change the AC mode | Integration loaded, Living AC is cool | User calls `climate.set_hvac_mode` → heat | Cloud `POST .../aircon_settings` is sent; climate state is `heat` | happy | `test_set_hvac_mode_posts_aircon_settings_and_updates_state` |
| Cloud goes down | Sensors were reporting 22.5 °C | Cloud TCP fails on the next poll (`homeassistant.update_entity`) | Temperature state is `unavailable` | state | `test_cloud_down_makes_sensors_unavailable_then_recovery` |
| Cloud comes back | Sensors were `unavailable` | Cloud answers again, temperature is now 23.0 | Temperature state is `23.0`, not `unavailable` | state | same test |
| Local climate survives a cloud outage | Living AC uses Fujitsu local IR | Cloud goes down | Cloud sensors are `unavailable`; the climate entity is not | state | `test_cloud_down_cloud_climate_unavailable_local_climate_stays` |
| Local IR fails, cloud fallback | Living AC uses local IR; `POST http://remo/messages` returns 500; cloud is up | User calls `climate.set_hvac_mode` → heat | A local POST is attempted, then a cloud `aircon_settings` POST; state is `heat`; `last_command_path` is `cloud` | state | `test_local_ir_failure_falls_back_to_cloud` |
| 429 storm | Integration loaded | Three polls in a row return HTTP 429 | Repair issue `nature_remo` / `rate_limit` is open; sensors are `unavailable` | boundary / state | `test_429_storm_opens_repair_and_clears_on_recovery` |
| 429 recovery | Repair issue is open | The next poll succeeds | The repair issue is gone; sensors are available again | state | same test |
| New appliance, no reload | Only Living AC exists | The Nature app adds Quiet AC; the next poll runs | `climate` for unique id `nature_remo_climate_ac2` appears; existing unique ids are unchanged; a second poll does not duplicate it | happy / state | `test_new_aircon_appears_after_cloud_refresh` |
| Custom entity ids survive | Registry already has `climate.bottom_reeme_nature_remo_living_room_fujitsu` (and a few siblings) keyed by the frozen unique ids | The integration is set up after `has-entity-name` | Those entity_ids and unique_ids are unchanged; states exist under the custom ids | regression | `test_existing_entity_ids_and_unique_ids_are_unchanged` |
| Discover a new Remo | Zeroconf `_remo._tcp` on the LAN, no entry yet | HA starts a zeroconf flow; user confirms with a token | A config entry is created | happy | `test_discovery_new_device_confirm_creates_entry` |
| Discover an already-configured Remo | Entry exists, Remo already in the device registry | The same Remo is seen at a new IP | The stored IP is updated in place (no second entry) | state | `test_discovery_updates_existing_host` / `test_discovery_updates_live_local_client` |
| Abort duplicate account | An entry for this Nature account already exists | Zeroconf confirm is completed with the same token | Flow aborts as already configured | negative | `test_discovery.py` |

## Gaps (not automated yet)

These stories are real, but they are not driven end-to-end through the public
surface in this matrix. Unit tests may cover pieces of them.

- **Set temperature / fan / swing** via `climate.set_temperature` and related services (unit-tested on the entity, not via `hass.services`).
- **Light on/off and `nature_remo.send_light_mode`** through the service registry with recorded `POST .../light` payloads.
- **Remote button press** (`remote.send_command` / learned signal) through the service registry.
- **Oshirase toggle** (`switch.turn_on` / `turn_off`) when local Fujitsu protocol is enabled.
- **Local IR success path**: `POST /messages` returns 2xx, `last_command_path` is `local`, no cloud POST.
- **Physical remote press**: local poller `GET /messages` returns a new Fujitsu frame, climate state follows it.
- **Token revoked after setup**: next poll is 401, HA shows the reconfigure / re-auth prompt.
- **Reconfigure with a token from a different Nature account** is rejected (covered by config-flow unit tests, not this matrix).
- **Stale device removal** from the device registry UI after the Remo leaves the account.
- **LAN mDNS confirmation**: `avahi-browse -r -t _remo._tcp` on the Home Assistant LAN found no Remo on 2026-11-13 or 2026-11-26 (likely another subnet). Discovery code is still tested with a fake zeroconf advertisement.
- **Illuminance scale / missing motion `created_at` / unknown smart-meter EPC**: coordinator unit tests, not user-visible oracles in this file.
- **entity-disabled-by-default for last-motion**: not implemented; needs Evan's OK. No scenario until then.

Do not add tests only to raise a mutation score. Close a mutmut survivor only
when the mutant changes a user-visible oracle in this matrix (or a clearly
missing row that should have been here).

## Mutation testing notes

A scoped mutmut run (venv-only, `setup.cfg`) targeted `climate.py`, `api.py`, and
`local_api.py`. Most survivors are equivalent (log wording, timeout 15 vs 16,
`//` vs `/` on status codes, exception message text). A few real contract
holes were closed with tests that fail on the mutant and pass on the original:

- `GET /messages` must use the Remo URL and `X-Requested-With`; HTTP 204 is
  "no signal" and must not parse a body.
- `GET /1/users/me` must send `Authorization: Bearer <token>` to the users/me URL.

Remaining survivors were left on purpose; do not add tests just to raise the score.
