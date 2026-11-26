# Mutmut survivor sample after the systematic pass (seed 20261126)

Full rerun after commits `54a612f` (climate), `a51e1b1` (api), and `1f14290` (local_api):

- **1521** mutants, **969** caught, **552** survived, **0** timeout, **0** inconclusive
- Score: **969 / (969+552) = 63.7%** (was 788/1492 = 52.8% with 704 survivors)
- Survivors by file: climate 433, api 110, local_api 9

30 of the 552 survivors were drawn at random (`random.Random(20261126)`). Each has a one-line classification.

| # | Mutant | Class | Reason |
|---|--------|-------|--------|
| 1 | api._async_get_user__mutmut_10 | out of contract | Timeout argument omitted; FakeSession is not time-bound |
| 2 | api.NatureRemoAPI._get__mutmut_12 | equivalent | `_raise_for_status` context string is log/message only |
| 3 | api.NatureRemoAPI._log_rate_limit__mutmut_14 | equivalent | Rate-limit helper only logs header values |
| 4 | api.NatureRemoAPI.send_command_climate__mutmut_39 | equivalent | Log format args only |
| 5 | api.NatureRemoAPI.send_command_signal__mutmut_12 | equivalent | Error-body text only; the signal POST still fails the same way |
| 6 | climate._async_setup_entry__mutmut_103 | equivalent | Log wording |
| 7 | climate._async_setup_entry__mutmut_79 | equivalent | `None` and `LOCAL_PROTOCOL_NONE` are both non-local when no IP is configured |
| 8 | climate.LocalMessagePoller.async_poll__mutmut_25 | equivalent | Recorded `/messages` frames always include `data`; the default is unused |
| 9 | climate.LocalMessagePoller.async_poll__mutmut_45 | equivalent | Debug log wording |
| 10 | climate.NatureRemoClimate.__init____mutmut_42 | equivalent | `_swing_mode` default is overwritten by the first coordinator update |
| 11 | climate.NatureRemoClimate.__init____mutmut_44 | equivalent | Same: first cloud settings overwrite `"AUTO"` |
| 12 | climate.NatureRemoClimate._accept_cloud_settings__mutmut_7 | equivalent | `updated_at` is also in the `sorted(settings.items())` fallback |
| 13 | climate.NatureRemoClimate._async_local_set__mutmut_100 | real | Cloud fallback posts `air_direction=None` when the user set swing |
| 14 | climate.NatureRemoClimate._async_local_set__mutmut_124 | equivalent | Log hex dump only |
| 15 | climate.NatureRemoClimate._async_local_set__mutmut_130 | equivalent | Log argument only |
| 16 | climate.NatureRemoClimate._async_local_set__mutmut_9 | equivalent | Log argument only |
| 17 | climate.NatureRemoClimate._async_local_set__mutmut_96 | real | Cloud fallback posts `air_volume=None` when the user set fan |
| 18 | climate.NatureRemoClimate._async_restore_local_state__mutmut_17 | equivalent | Restored `_button="XXXX"` is still not `power-off`, so on/off is unchanged |
| 19 | climate.NatureRemoClimate._async_restore_local_state__mutmut_54 | equivalent | Debug log wording |
| 20 | climate.NatureRemoClimate._async_restore_local_state__mutmut_57 | equivalent | Debug log argument only |
| 21 | climate.NatureRemoClimate._fan_to_protocol__mutmut_2 | real | `if name or name == "auto"` maps a numeric fan such as `"2"` to protocol `auto` |
| 22 | climate.NatureRemoClimate.async_set_hvac_mode__mutmut_10 | out of contract | i18n `translation_key` |
| 23 | climate.NatureRemoClimate.async_set_hvac_mode__mutmut_58 | out of contract | Missing `temp` default; success payloads include `temp` |
| 24 | climate.NatureRemoClimate.async_set_hvac_mode__mutmut_72 | out of contract | Missing `vol` default; success payloads include `vol` |
| 25 | climate.NatureRemoClimate.async_set_hvac_mode__mutmut_84 | equivalent | Missing `button` default `None` vs `""` is still not `power-off` |
| 26 | climate.NatureRemoClimate.async_set_swing_mode__mutmut_5 | out of contract | i18n `translation_domain` |
| 27 | climate.NatureRemoClimate.async_set_swing_mode__mutmut_8 | out of contract | i18n `translation_domain` |
| 28 | climate.NatureRemoClimate.async_set_temperature__mutmut_21 | out of contract | i18n `translation_key` |
| 29 | climate.NatureRemoClimate.async_set_temperature__mutmut_25 | out of contract | i18n placeholders |
| 30 | climate.NatureRemoClimate.update_status__mutmut_17 | out of contract | External humidity is not in the scenario matrix (no humidity option configured) |

Totals: **3 real**, **18 equivalent**, **9 out of contract**.

Sample real-gap rate: **3/30 = 10%**. Extrapolated to the 552 survivors: **~55** remaining real gaps (rough 95% CI about 3–23% → 17–127). Down from the earlier 19/60 = 31.7% (~223 of 704).

The three remaining sampled real gaps are: cloud-fallback fan/swing payload keys, and `_fan_to_protocol` treating a named fan as `auto`. They were not closed before this rerun.

Do not chase equivalent or out-of-contract survivors.
