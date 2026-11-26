# Mutmut survivor sample (seed 20261126)

60 of 704 survivors were drawn at random across `climate.py` (41), `api.py` (14), and `local_api.py` (5) after commit 4aac402. Each is classified as **equivalent**, **real gap**, or **out of contract**, with a one-line reason. Real gaps are closed by the contract tests named in the last column.

Sample real-gap rate: **19/60 ≈ 31.7%**. Extrapolated to the 704 survivors: **~223 real gaps** (binomial 95% CI roughly 21–44% → about 148–310), before this round's closing tests. After those tests land, the 19 sampled real gaps should be caught; the remaining ~0.32 × 644 unsampled survivors are still an estimate, not a new score.

Do not chase equivalent or out-of-contract survivors.

| # | Mutant | Class | Reason | Closed by |
|---|--------|-------|--------|-----------|
| 1 | climate.NatureRemoClimate._async_local_set__mutmut_71 | real | `power_on=None` drops the Fujitsu power-on bit when turning on from off | `test_local_turn_on_from_off_sets_power_on_bit` |
| 2 | climate.NatureRemoClimate._async_local_set__mutmut_10 | equivalent | Log argument only | |
| 3 | climate._async_setup_entry__mutmut_70 | equivalent | Log argument only | |
| 4 | api.NatureRemoAPI.send_light_command__mutmut_22 | equivalent | Log argument only | |
| 5 | api.NatureRemoAPI.send_command_signal__mutmut_11 | real | Success status 200 treated as failure (`!= 201`) | `test_remote_send_command_posts_signal_and_rejects_unknown` |
| 6 | climate.LocalMessagePoller.__init____mutmut_4 | equivalent | `_last_raw` init is unused; first poll baselines via `_baseline_done` | |
| 7 | climate.NatureRemoClimate.async_set_temperature__mutmut_7 | real | `kwargs.get(None)` drops the `hvac_mode` passed with set temperature | `test_local_set_temperature_can_include_hvac_mode` |
| 8 | climate.NatureRemoClimate.async_set_fan_mode__mutmut_7 | out of contract | i18n `translation_domain` | |
| 9 | api.NatureRemoAPI.parse_smart_meter_properties__mutmut_17 | equivalent | Missing EPC `or 1` still matches no property branch | |
| 10 | climate.NatureRemoClimate._async_cloud_climate_command__mutmut_6 | out of contract | i18n `translation_domain` | |
| 11 | api.NatureRemoAPI.send_light_command__mutmut_39 | equivalent | Log format args only | |
| 12 | api.NatureRemoAPI.send_light_command__mutmut_30 | equivalent | `_raise_for_status` context string is log-only | |
| 13 | climate.NatureRemoClimate.async_set_temperature__mutmut_11 | out of contract | i18n `translation_domain` | |
| 14 | climate.LocalMessagePoller.async_poll__mutmut_45 | equivalent | Debug log wording | |
| 15 | climate.NatureRemoClimate._accept_cloud_settings__mutmut_6 | equivalent | `updated_at` is also in `sorted(settings.items())` fallback | |
| 16 | climate.NatureRemoClimate.async_set_swing_mode__mutmut_9 | out of contract | i18n placeholders | |
| 17 | climate.NatureRemoClimate.async_set_hvac_mode__mutmut_14 | out of contract | i18n placeholders | |
| 18 | api.NatureRemoAPI._log_rate_limit__mutmut_2 | equivalent | Rate-limit helper is log-only | |
| 19 | climate.NatureRemoClimate.__init____mutmut_36 | real | `remo_device_id = None` prevents the local poller from starting | `test_physical_remote_press_updates_climate_after_baseline` |
| 20 | climate.NatureRemoClimate.apply_remote_ir_state__mutmut_26 | real | Falsy `_has_local_state` lets a later cloud poll overwrite a physical-remote press | `test_physical_remote_press_updates_climate_after_baseline` |
| 21 | api.NatureRemoAPI.parse_smart_meter_properties__mutmut_56 | real | Unit 0x03 scale 0.001 becomes 1.001 | `test_parse_smart_meter_milli_unit_scale` |
| 22 | api.NatureRemoAPI._log_rate_limit__mutmut_28 | equivalent | Log argument only | |
| 23 | climate.NatureRemoClimate._swing_from_protocol__mutmut_12 | equivalent | Case-sensitive `"SWING"` misses, but default names end in `"swing"` anyway | |
| 24 | climate.NatureRemoClimate._fan_from_protocol__mutmut_2 | equivalent | Failed `"auto"` match still falls through to `return "auto"` | |
| 25 | climate.NatureRemoClimate._fan_levels__mutmut_14 | real | Removing `"mid"` from the sort order mis-maps named fan levels | `test_fan_and_swing_protocol_helpers` |
| 26 | climate.NatureRemoClimate._fan_levels__mutmut_17 | real | `"HIGH"` is not in the sort order, so `"high"` is mis-ranked | `test_fan_and_swing_protocol_helpers` |
| 27 | climate.NatureRemoClimate.update_status__mutmut_177 | equivalent | Default `{}` and `None` are both falsy for missing `blow` | |
| 28 | climate.NatureRemoClimate._async_local_set__mutmut_92 | real | Cloud fallback posts `TEMPERATURE` instead of `temperature` | `test_local_ir_failure_falls_back_to_cloud` (payload key) |
| 29 | climate._async_setup_entry__mutmut_145 | equivalent | Log argument only | |
| 30 | api.NatureRemoAPI._log_rate_limit__mutmut_32 | equivalent | Log wording | |
| 31 | climate.NatureRemoClimate.async_set_hvac_mode__mutmut_2 | equivalent | Log argument only | |
| 32 | climate.LocalMessagePoller.async_poll__mutmut_47 | equivalent | Debug log wording | |
| 33 | climate.NatureRemoClimate.async_set_swing_mode__mutmut_16 | real | Cloud payload key `operation_mode` is mangled | `test_set_temperature_fan_and_swing_via_services` |
| 34 | api.NatureRemoAPI.send_command_climate__mutmut_27 | equivalent | Log wording | |
| 35 | climate.NatureRemoClimate._fan_from_protocol__mutmut_8 | equivalent | `names[0]` is already `"auto"` in the default list | |
| 36 | climate.NatureRemoClimate.async_set_hvac_mode__mutmut_39 | equivalent | Log wording | |
| 37 | climate.NatureRemoClimate.apply_remote_ir_state__mutmut_15 | real | Inverting `!= MODE_DRY` applies heat temperature only in dry | `test_physical_remote_press_updates_climate_after_baseline` |
| 38 | climate.NatureRemoClimate._fan_levels__mutmut_11 | real | `"LOW"` is not in the sort order, so `"low"` is mis-ranked | `test_fan_and_swing_protocol_helpers` |
| 39 | climate.NatureRemoClimate.async_set_hvac_mode__mutmut_50 | equivalent | Default only when `mode` is missing; success payloads include it | |
| 40 | climate._async_setup_entry__mutmut_86 | real | `local_protocol=None` forces cloud even when local IR is configured | `test_local_ir_success_does_not_call_cloud` |
| 41 | climate.NatureRemoClimate._async_restore_local_state__mutmut_27 | real | `attrs.get(None)` skips restoring `fan_mode` | `test_restore_local_state` |
| 42 | climate.NatureRemoClimate.async_set_temperature__mutmut_13 | out of contract | i18n `translation_domain` | |
| 43 | climate._async_setup_entry__mutmut_59 | real | `local_api = None` disables local IR entirely | `test_local_ir_success_does_not_call_cloud` |
| 44 | climate.NatureRemoClimate.update_status__mutmut_101 | out of contract | Missing `temp` default; Nature payloads include `temp` | |
| 45 | climate.NatureRemoClimate._async_local_set__mutmut_46 | real | Local set forces `new_swing=None` and drops the current swing | `test_local_set_temperature_can_include_hvac_mode` |
| 46 | climate.NatureRemoClimate.async_set_fan_mode__mutmut_23 | equivalent | `_button` is not `"power-off"`, so HVAC on/off is unchanged | |
| 47 | climate.NatureRemoClimate.update_status__mutmut_115 | out of contract | Missing `vol` default; Nature payloads include `vol` | |
| 48 | climate.NatureRemoClimate.__init____mutmut_41 | real | Wrong `device_id` key leaves `remo_device_id` empty so the poller never starts | `test_physical_remote_press_updates_climate_after_baseline` |
| 49 | climate.NatureRemoClimate.__init____mutmut_43 | equivalent | Default unused because `device_id` is always present on coordinator devices | |
| 50 | climate.NatureRemoClimate.update_status__mutmut_189 | real | `HVACMode.AUTO` is appended as `None`, so auto disappears from `hvac_modes` | `test_set_temperature_fan_and_swing_via_services` |
| 51 | api.NatureRemoAPI.send_light_command__mutmut_21 | equivalent | Log argument only | |
| 52 | climate.NatureRemoClimate.async_set_swing_mode__mutmut_6 | out of contract | i18n placeholders | |
| 53 | api.NatureRemoAPI.send_light_command__mutmut_18 | real | Light success status 200 treated as failure (`!= 201`) | `test_light_turn_on_off_and_send_light_mode` |
| 54 | api.NatureRemoAPI.send_command_climate__mutmut_33 | equivalent | `_raise_for_status` context string is log-only | |
| 55 | api.NatureRemoAPI._raise_for_status__mutmut_3 | equivalent | Log wording | |
| 56 | local_api.NatureRemoLocalAPI.send_signal__mutmut_10 | equivalent | `//` vs `/` agrees for status 200, the only success used in tests | |
| 57 | local_api.NatureRemoLocalAPI.get_last_signal__mutmut_6 | out of contract | Timeout omitted; FakeSession is not time-bound | |
| 58 | local_api.NatureRemoLocalAPI.__init____mutmut_4 | out of contract | Timeout policy | |
| 59 | local_api.NatureRemoLocalAPI.get_last_signal__mutmut_3 | out of contract | Timeout policy | |
| 60 | local_api.NatureRemoLocalAPI.send_signal__mutmut_8 | out of contract | Timeout omitted; FakeSession is not time-bound | |

Totals: **19 real**, **28 equivalent**, **13 out of contract**.
