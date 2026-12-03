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
| Add a Nature account | Valid token, one Remo with Living AC, sensors, a light, a TV, a meter | User pastes the token in the config flow | Config entry is created; climate is `cool` at 24 °C; living temperature is `22.5`; friendly names are `Living AC` and `Living Temperature` (not `Living Living AC`) | happy | `test_user_adds_account_and_sees_climate_and_sensors`, `test_friendly_names_do_not_repeat_the_device_name` |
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
| Set temperature, fan, and swing | Living AC is cool at 24 °C | User calls `climate.set_temperature` 22, `set_fan_mode` 2, `set_swing_mode` swing | Cloud `aircon_settings` POSTs carry those values; climate attributes match | happy | `test_set_temperature_fan_and_swing_via_services` |
| Light on/off and light mode | Ceiling light is available | User calls `light.turn_on`, `light.turn_off`, then `nature_remo.send_light_mode` night | Light state follows the service; cloud `POST .../light` is sent (night uses button=night) | happy | `test_light_turn_on_off_and_send_light_mode` |
| Remote learned signal | TV remote has an `on` signal | User calls `remote.send_command` `on` | Cloud `POST .../signals/s1/send`; remote state is `on` | happy | `test_remote_send_command_posts_signal_and_rejects_unknown` |
| Unknown remote button | TV remote is loaded | User sends a command the Remo does not have | The service raises; no additional success state change is required | negative | same test |
| Oshirase toggle | Living AC uses Fujitsu local IR | User turns the oshirase switch on, then off | Switch state is `on`/`off`; climate attribute `oshirase` matches | happy | `test_oshirase_switch_toggles_climate_flag` |
| Local IR success | Living AC uses local IR; `POST /messages` returns 200 | User calls `climate.set_hvac_mode` → heat | A local POST is sent; no cloud `aircon_settings` POST; state is `heat`; `last_command_path` is `local` | happy / state | `test_local_ir_success_does_not_call_cloud` |
| Token revoked after setup | Integration is loaded | The next poll returns HTTP 401 | A reauth flow opens; pasting a new token for the same account restores entities | state / negative | `test_token_revoked_after_setup_starts_reauth` |
| Physical remote press | Living AC uses local poll; GET /messages first returns a cool frame, then a heat frame | Time advances by the local poll interval twice | The first frame is ignored as a baseline; after the second, climate is `heat` at 22 °C and `last_command_path` is `remote_ir` | state | `test_physical_remote_press_updates_climate_after_baseline` |
| Local on-from-off | Living AC uses local IR and is off | User sets heat | The posted IR frame has the power-on bit; climate is `heat` | happy | `test_local_turn_on_from_off_sets_power_on_bit` |
| Local set temperature with mode | Living AC uses local IR | User calls `climate.set_temperature` 22 with `hvac_mode` heat | Climate is `heat` at 22 °C; `last_command_path` is `local` | happy | `test_local_set_temperature_can_include_hvac_mode` |
| Two ACs on one Remo | Living AC and Quiet AC are both on the account | User adds the token | Both climate entities appear in `cool` | happy | `test_two_aircons_on_one_remo_are_both_set_up` |
| Local fan and swing | Living AC uses local IR | User sets fan `2` and swing `swing`, then temperature 22 | State keeps fan `2` and swing `swing`; the IR frame's fan/swing stay the same and temperature is 22 °C | happy | `test_local_fan_and_swing_are_sent_and_preserved` |
| Cool temperature floor | Living AC uses local IR; heat is set to 16 °C | User switches to cool | Target temperature becomes 18 °C (Fujitsu cool minimum) | boundary | `test_switching_heat_sixteen_to_cool_clamps_to_eighteen` |
| Climate turn on/off | Living AC uses local IR | User calls `climate.turn_off` then `climate.turn_on` | Off, then back to `cool` locally; the on frame has the power-on bit | happy | `test_climate_turn_on_and_off_use_local_ir` |
| Oshirase in the IR frame | Living AC uses local IR; oshirase is on | User sets heat | The posted frame has the oshirase bit; climate attribute is true | happy | `test_oshirase_is_encoded_in_the_local_ir_frame` |
| Options form fields | Account with Living Remo and Living AC loaded | User opens Configure | Exactly: interval, Living IP, external temperature/humidity sensor, local poll, Living AC protocol (en and ja labels); only this account's Remos; renamed Remo uses the user's name | happy | `test_options_flow.py` |
| Options save | Same | User fills every field and saves | Options hold exactly `update_interval`, `<device id>` IP, `external_temperature_dev1`, `external_humidity_dev1`, `local_poll_dev1`, `local_protocol_ac1`; a reload notification appears in the user's language | happy | `test_options_save_writes_each_field_to_its_stored_key`, `test_options_save_tells_the_user_to_reload_in_their_language` |
| Options saved while the cloud is down | Entry in setup retry, AR-RFF2J protocol stored | User changes the interval and IP and saves | `local_protocol_ac1` is kept (was erased before `cd056ac`) | negative / regression | `test_saving_options_while_the_cloud_is_down_keeps_local_ir_protocols` |
| Two Remos with the same name | Two unrenamed "Remo mini" | User opens Configure and sets two IPs | Two distinct field sets (id suffix); each IP lands on its own device (one shared field before `40ab0ab`) | negative / regression | `test_two_remos_with_the_same_name_each_get_their_own_fields` |
| Poll interval option | `update_interval` 30 | Time advances 31 s | The cloud is polled again (default: only after 60 s) | state | `test_cloud_is_polled_at_the_configured_interval` |
| Discovery identity | Known Remo has a MAC connection / Nature id | `_remo._tcp` advertises MAC (any spelling), serial suffix, hostname or TXT id | Abort `already_configured` and the stored IP follows; unrelated TXT keys and short serials never match | happy / negative | `test_discovery_matching.py` |
| Discovery reload rule | Loaded entry, AR-RFF2J set, no live LAN client | New IP is discovered | Entry reloads once; no reload when not loaded, cloud-only, or a live client was retargeted | state | `test_new_ip_reloads_*`, `test_new_ip_does_not_reload_*`, `test_live_client_retargeted_*` |
| Add account end to end | Fake cloud only | User types ` tok ` (and optionally a name) | `/users/me` is called with `Bearer tok`; title = typed name, else nickname, else "Nature Remo"; duplicate tokens abort before any cloud call | happy / negative | `test_config_flow_user_view.py` |
| Replace token | Entry "Holiday house" | Reauth or reconfigure with a new token | Form names the entry; new token is checked and stored; a reply without an id is accepted | happy | `test_token_replacement_form_*`, `test_reauth_accepts_*` |
| Light and remote refusals | Cloud down, unsupported mode, missing power button, unknown command | User calls the service | Translated errors `cannot_connect`, `unsupported_mode` (placeholder mode), `power_command_missing` (command, name), `unknown_command`; nothing is sent and state is unchanged | negative | `test_user_facing_errors.py` |
| send_light_mode with the cloud down | Light loaded | Cloud TCP fails | `HomeAssistantError` `cannot_connect` (raw exception before `3f31c26`); light keeps its state | negative / regression | `test_send_light_mode_with_the_cloud_down_reports_cannot_connect` |
| Readings for dashboards | Remo + meter loaded | — | Every reading has its unit, device class and state class; a sensor-only or motion-only Remo is its own named Nature device | happy | `test_sensors_user_view.py` |
| Motion window | Last motion 4 min ago | Time passes | `on` at 4:59, `off` at exactly 5:00 | boundary | `test_motion_turns_off_five_minutes_after_the_last_movement` |
| Added later | Account loaded | A Remo, a humidity reading, a meter, or an AR-RFF2J AC behind a cloud-only AC appears | Their entities appear on the next poll / at setup | state | `test_dynamic_additions.py` |
| Local send held vs cloud | Living AC was just set to heat 22 °C locally; cloud still says cool 24 | The next cloud poll runs | Climate stays heat at 22 °C with `last_command_path=local` | state | `test_local_send_is_held_against_an_immediate_cloud_poll` |
|| Local off fallback | Local IR POST returns 500 | User turns the AC off | Cloud POST has `button=power-off`; state is `off`; `last_local_error` mentions 500 | state | `test_local_off_fallback_posts_power_off_button` |
|| Local fallback posts correct keys | Local IR POST returns 500 | User sets cool | Cloud fallback POST carries `operation_mode=cool`, `button=""`, `temperature=24`; no renamed keys | happy | `test_local_set_fallback_posts_operation_mode_and_button_keys`, `test_local_off_fallback_posts_power_off_button_key`, `test_scenario_local_fallback_posts_correct_keys` |
|| Local poll stays off | Local IR is enabled but poll is not | Time passes and GET /messages would show a heat frame | Climate stays cool at 24 °C | negative | `test_local_polling_is_off_until_the_user_enables_it` |
|| Local poll stays off (strong) | No poll option set | The /messages endpoint is never called | `get_last_signal` call count is 0 | negative | `test_local_polling_stays_off_until_enabled_asserts_no_poll_calls`, `test_scenario_local_polling_off_until_enabled` |
|| Local poll on stores poller | Poll option and protocol are set | Setup completes | `local_pollers[dev1]` is not None; poll option is True | state | `test_scenario_local_polling_on_applies_changed_frame` |
| Room temperature | Remo reports 22.5 °C, then 23 °C | A poll runs | Climate `current_temperature` follows 22.5 then 23 | state | `test_device_room_temperature_updates_on_poll` |
| External temperature sensor | Options point climate at `sensor.ext_temp` | The sensor is 19.5 °C, then 21 °C | Climate `current_temperature` follows the external sensor | happy | `test_climate_room_temperature_follows_the_remo_then_an_external_sensor` |
| Cloud POSTs authorize with Bearer | Integration is loaded | User sets HVAC, turns on a light, or sends a remote signal | Each cloud POST has `Authorization: Bearer tok` | happy | `test_cloud_posts_send_authorization_bearer` |
| Default meter scale | Meter reports sold 2, instant 300 W, no unit EPC | User adds the account | `sold_power` is 2 kWh, `buy_power` is 0, `current_power` is 300 W | happy | `test_default_meter_sensors_use_unit_one` |
| Smart-meter unit and coefficient | Meter properties include coefficient 2, unit 0x03, ignored EPC 215, buy 5000, sold 2000 | User adds the account; later polls use every documented unit | Buy is 10 kWh and sold is 4 kWh at first; later values follow the unit table | happy / boundary | `test_smart_meter_scales_buy_and_sold_energy` |
| Local IR 2xx and host URL | Local host is stored as `http://198.51.100.50/`; POST /messages returns 201 | User sets heat | The POST goes to `http://198.51.100.50/messages` (one slash); climate is heat; `last_command_path` is `local` | boundary | `test_local_ir_accepts_any_2xx_and_normalizes_host_slash` |
| Fan 2 on local IR | Living AC uses local IR | User sets fan `2` | Climate shows fan `2` and the posted Fujitsu frame is a real level, not `auto` | happy | `test_fan_2_is_carried_on_local_ir_not_as_auto` |
| Fallback fan/swing | Local IR POST returns 500 | User sets fan `2` and swing `swing` | Cloud fallback posts `air_volume=2` and `air_direction=swing`; no field is `None` | state | `test_local_fallback_fan_and_swing_never_post_none` |
| Physical remote fan | Local poll is on; a medium-fan cool frame arrives after the baseline | Time advances | Climate fan mode is `2`, not `auto` | state | `test_physical_remote_medium_fan_shows_as_2` |
| Physical remote baseline | Local poll is on; the first /messages frame is heat while the cloud AC is cool | Time advances once | Climate stays cool; the first frame is not treated as a press | state | `test_physical_remote_baseline_frame_is_not_applied_as_press` |
| Physical remote auto fan | Local poll is on; an auto-fan cool frame arrives after a medium-fan baseline | Time advances | Climate fan mode is `auto`, not `1` | state | `test_physical_remote_auto_fan_shows_as_auto` |
|| Cloud set HVAC keeps swing | Cloud-only Living AC; current swing is `still` | User sets heat | Climate is heat and swing stays `still` (from the response `dir`) | state | `test_cloud_set_hvac_mode_keeps_swing_from_response_dir` |
|| Cloud set HVAC applies full response | AC is heat at 20 °C, fan low, swing vertical | User sets cool | Climate is cool at 24 °C, fan auto, swing swing (from the response dict) | happy | `test_cloud_set_hvac_mode_applies_temp_fan_swing_from_response`, `test_cloud_set_hvac_mode_heat_applies_response_keys`, `test_scenario_cloud_hvac_mode_change_visible` |
|| Local IR off must not apply temperature | AC is cool at 24 °C | User turns off with temp 20 | AC is off; temp stays 24 °C (not 20) | **BUG**: climate.py:1136 unconditionally applies new_temp even when mode is OFF | test disabled until fix |
| Cloud set temperature keeps mode | Cloud-only Living AC is already heat | User sets 22 °C only | The POST carries `operation_mode=warm`; climate stays heat at 22 °C | state | `test_cloud_set_temperature_only_preserves_operation_mode` |
| Physical remote swing mapping | Local poll is on; frames arrive for Fujitsu off, horizontal, vertical, and both after a still baseline | Time advances | Climate shows `still` for off and `swing` for horizontal, vertical, and both; `last_command_path` is `remote_ir` | state | `test_physical_remote_swing_frames_map_off_and_swing` |
| Local swing encode | Living AC uses local IR | User sets swing `still`, then `swing` | Posted frames decode to Fujitsu `off` and `vertical` (never `auto`/`None`) | happy | `test_local_swing_still_and_swing_encode_off_and_vertical` |
| Stale Remo removal | Living and Bedroom Remos are on the account, then Bedroom disappears from the cloud | User removes Bedroom from the device registry; tries to remove Living while it is still live | Bedroom is removed; Living is rejected and stays | state / negative | `test_stale_remo_can_be_removed_live_remo_cannot` |
| Discover a new Remo | Zeroconf `_remo._tcp` on the LAN, no entry yet | HA starts a zeroconf flow; user confirms with a token | A config entry is created | happy | `test_discovery_new_device_confirm_creates_entry` |
| Discover an already-configured Remo | Entry exists, Remo already in the device registry | The same Remo is seen at a new IP | The stored IP is updated in place (no second entry) | state | `test_discovery_known_device_updates_ip` / `test_discovery_updates_live_local_client` |
| Discovery ignores a foreign IP | Another integration stored this IP; no Remo is configured | `_remo._tcp` is seen | A confirm form opens; the other entry is unchanged | negative | `test_discovery_ignores_other_integration_with_same_ip` |
| Discovery ignores protocol options | Entry has `local_protocol_*` strings but no stored Remo IP | `_remo._tcp` is seen for a new Remo | A confirm form opens; protocol options are not overwritten | negative | `test_discovery_does_not_treat_protocol_options_as_a_known_remo` |
| Discovery updates only the matching Remo | Entry has a Remo and a sibling AC, each with a stored host | The Remo is seen at a new IP | Only the Remo's host changes; the AC's host stays | state | `test_discovery_updates_only_the_matching_remo_not_a_sibling` |
|| Discovery updates only the matching live client | Two live LAN clients; the advertised Remo is one of them | The Remo is seen at a new IP | Only that client's host changes; the entry is not reloaded | state | `test_discovery_updates_only_the_matching_live_client_without_reload` |
|| Coordinator 429 creates issue on 3rd | Three consecutive 429 responses | — | Repair issue `nature_remo/rate_limit` is open after the 3rd hit; not after 1st or 2nd | boundary | `test_coordinator_rate_limit_creates_issue_on_3rd_hit` |
|| Coordinator 429 clears on recovery | 3 consecutive 429s created the issue | The next poll succeeds | The issue is gone; `_rate_limit_hits` resets to 0 | state | `test_coordinator_rate_limit_clears_on_recovery` |
|| Coordinator auth error | Cloud returns 401 | A poll runs | `ConfigEntryAuthFailed` is raised | negative | `test_coordinator_auth_error_raises_config_entry_auth_failed` |
|| Coordinator motion Z timestamp | Motion `created_at` ends in `Z` | A poll runs | `last_motion` is timezone-aware | happy | `test_coordinator_motion_created_at_with_trailing_z` |
|| Coordinator sparse payload | Device has no `newest_events`; appliance has no `signals`; meter has no smart_meter data | A poll runs | No crash; devices/remotes still appear | negative | `test_coordinator_sparse_payload_no_crash` |
| Abort duplicate account | An entry for this Nature account already exists | Zeroconf confirm is completed with the same token | Flow aborts as already configured | negative | `test_discovery.py` |
| Last-motion off by default | Fresh setup, no pre-existing last-motion row | The integration is set up | Last-motion (`dev1_last_motion`) is in the registry, disabled by the integration, and has no HA state; temperature (`nature_remo_sensor_dev1_te`) and binary motion (`dev1_motion`) stay enabled with state | state / registry | `test_last_motion_disabled_by_default_fresh_setup` |
| Existing last-motion stays enabled | Registry already has `sensor.bottom_reeme_living_last_motion` keyed by `dev1_last_motion` | The integration is set up after last-motion became disabled-by-default | That entity_id and unique_id are unchanged; the row stays enabled with a state | regression | `test_existing_last_motion_row_stays_enabled_with_state`, `test_existing_entity_ids_and_unique_ids_are_unchanged` |

## Gaps (not automated yet)

- **Reconfigure with a token from a different Nature account** is rejected (covered by config-flow unit tests, not this matrix).
- **LAN mDNS confirmation**: `avahi-browse -r -t _remo._tcp` on the Home Assistant LAN found no Remo on 2026-11-13 or 2026-11-26 (likely another subnet). Discovery code is still tested with a fake zeroconf advertisement.
- **Illuminance scale / missing motion `created_at` / unknown smart-meter EPC**: coordinator unit tests, not user-visible oracles in this file.

A fresh 30-survivor sample (seed 20261126) after the rerun is in `docs/mutmut-survivor-sample-20261126-rerun.md`: 3 real (10%), 18 equivalent, 9 out of contract. Extrapolated remaining real gaps among the 552: ~55.

Do not add tests only to raise a mutation score. Close a mutmut survivor only
when the mutant changes a user-visible oracle in this matrix (or a clearly
missing row that should have been here).

## Mutation testing notes

A scoped mutmut run (venv-only, `setup.cfg`) targeted `climate.py`, `api.py`, and
`local_api.py`. The first scoped run was 1492 mutants, 788 caught, 704 survived (~52.8%). After the climate/api/local_api contract-test pass, a full rerun was **1521 mutants, 969 caught, 552 survived, 0 timeout, 0 inconclusive (~63.7%)**. After the 40-sample contract tests, an honest retest of previously survived mutants is **1521 mutants, 999 caught, 522 survived, 0 timeout, 0 inconclusive (999/1521 = 65.7%)**; see `docs/mutmut-survivor-rerun-20261126-4156f1e.md`. After the swing-contract tests, a climate-only retest is **1521 mutants, 1004 caught, 517 survived (1004/1521 = 66.0%)**; see `docs/mutmut-survivor-rerun-20261126-efb2f79.md`. A 49-survivor api+local_api sample (seed 2026112615) found 0 real gaps (`docs/mutmut-survivor-sample-20261126-api-local.md`).

**2026-11-27 reset-push aggregate:** 10 modules (final run) **2003 mutants, 1616 killed, 387 survived (80.7%)**; 3 modules (core3 run) **1521 mutants, 1007 killed, 514 survived (66.2%)**. Total across all 13 modules: **3524 mutants, 2623 killed, 901 survived (74.4%)**. Baseline was 1169/1929 = 60.6%.

A random sample of 60 of those 704 (seed 20261126; 41 climate / 14 api /
5 local_api) is classified in `docs/mutmut-survivor-sample-20261126.md`:
19 real (31.7%), 28 equivalent, 13 out of contract. Extrapolated real-gap
rate among the 704 is ~223 (rough 95% CI 148–310). This round closes all 19
sampled real gaps with contract tests (service payload keys, local power-on,
physical-remote baseline + hold vs cloud, milli-kWh meter unit, fan sort
order, restore fan_mode, hvac_modes includes auto). Equivalent and
out-of-contract survivors are left on purpose.

Earlier closes still apply:

- `GET /messages` must use the Remo URL and `X-Requested-With`; HTTP 204 is
  "no signal" and must not parse a body.
- `GET /1/users/me` must send `Authorization: Bearer <token>` to the users/me URL.
