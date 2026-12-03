# Core nature_remo vs this fork (live install, 2026-12-03)

**Verdict:** Keep the fork. For this house it is at least as good as Home Assistant 2026.11.3's built-in `nature_remo` on every sensor this account actually has, and it is the only option that provides the climates, the QUADS remote, the oshirase switch, the motion binary sensor, and local Fujitsu IR. Core is not a drop-in replacement. Switching to it would drop those platforms and would change sensor unique IDs, which would break dashboards and automations.

This updates the earlier 20:46 JST code-level note with a live, read-only check at **22:37 JST** (Asia/Tokyo). No AC commands were sent, live Home Assistant was not restarted, and nothing was pushed. A scratch Home Assistant had been prepared earlier but was never started; it was left alone so as not to spend cloud rate-limit budget.

## Live install (verified)

- Home Assistant **2026.11.3**, time zone Asia/Tokyo.
- Custom component files under `/mnt/homeassistant/custom_components/nature_remo` were installed at 20:43 JST and **match** `/mnt/projects/nature-remo-qs` (hashes checked on coordinator, climate, sensor, binary_sensor, manifest, and related files). Manifest version **0.4.0**. Installed from commit **0402c99** (`test: coordinator copes with appliances lacking hub info; Z timestamps read as UTC`).
- Config entry **Nature Remo**, source `user`, state **loaded**, options/reconfigure/unload supported. Entry `data` and `options` are no longer returned by the 2026.11 websocket API, so interval and local-IP settings were confirmed from live entity attributes instead of the entry payload.
- HA backup from before the install: `bcf64828` ("pre-nature-remo-fork-20261203"). File backup: `/root/backups/ha/nature-remo-fork-20261203/` (previous tree was at `689efbf`).
- Marketplace/HACS still reports `update.nature_remo_update` installed version **c0f8df1**. That is stale metadata. The files on disk are the quality-scale build above, not `c0f8df1`.

## What core 2026.11.3 provides

Built-in integration (`homeassistant.components.nature_remo`, codeowners `@tnj`, Bronze, `aionatureremo==0.4.0`):

- Platforms: **sensor only**. Cloud polling only. No climate, remote, light, switch, binary sensor, diagnostics, discovery, options, or services.
- Config: token only, entry data key `api_token`.
- Per Remo device: temperature (°C, measurement), humidity (%, measurement), illuminance (measurement, **no device class and no unit** — Nature's value is a relative 0–200 scale, not lux), last motion (timestamp).
- Smart meter, if present: instantaneous power (W), imported energy (kWh, total increasing), exported energy (kWh, total increasing).
- Unique IDs: `<device_id>_temperature` / `_humidity` / `_illuminance` / `_last_motion`; `<appliance_id>_<key>` for meter sensors.
- Polling: **60 s**, two sequential cloud calls per cycle (`get_devices` then `get_appliances`), aimed at Nature's account-wide **30 requests / 5 minutes**.
- Rate limit: on HTTP 429, `UpdateFailed` with `retry_after` until `X-Rate-Limit-Reset`, so polling waits out the window instead of retrying immediately.

## What the fork provides

Custom integration (codeowners `@nanosns`, `@imasaru`, in-tree aiohttp client, `iot_class: cloud_polling`, zeroconf `_remo._tcp.local.`):

- Everything core offers for Remo sensors and, if a meter exists, the same three smart-meter sensors (`current_power` / `buy_power` / `sold_power`). This account has no `EL_SMART_METER` appliance, so no meter entities appear — that is account data, not a missing fork feature. (The earlier note that "core would add only smart-meter sensors" was too strong: the fork already implements them.)
- Plus: climate (AC, cloud, and local IR for Fujitsu AR-RFF2J), remote (IR signals), light, oshirase switch, motion **binary_sensor**, options flow, reauth/reconfigure, diagnostics, `nature_remo.send_light_mode`.
- Sensor unique IDs (different from core): `nature_remo_sensor_<id>_te` / `_hu` / `_il`; `<id>_last_motion`; motion is `<id>_motion`.
- Last-motion is diagnostic and disabled by default in code. On this install it is enabled and **hidden by the user**.
- Polling: default **60 s**, also two cloud calls per cycle, interval adjustable in options. Local Fujitsu IR polls the Remo on the LAN every **2 s** and does not spend the cloud budget.
- Rate limit: logs `X-Rate-Limit-*` headers, raises `UpdateFailed` on 429, and opens a **repair issue after three consecutive 429s** (cleared on the next success). It does **not** apply core's `retry_after` backoff, so it will keep retrying on the normal 60 s interval.

## Live entities (fork, verified 22:37 JST)

Ten `nature_remo` platform entities. Nine are available; the East Daikin climate is disabled by the user (as intended). All available entities have real states.

| Entity | State at 22:37 JST | Notes |
|---|---|---|
| `climate.bottom_reeme_nature_remo_living_room_fujitsu` | `off` | Local IR active: protocol `fujitsu_arrff2j`, host `192.0.2.10`, `last_command_path: local`, oshirase off. Modes: off, cool, heat, dry, auto. Fan: 1/2/3/4/auto (currently 1). Swing: still/swing (currently still). Target 24.0 °C, step 0.5, range 16–30. Current 25.7 °C / 58%. Features: target temp, fan, swing, turn on, turn off. |
| `climate.bottom_reeme_nature_remo_toshiba` | `off` | Cloud only. Modes: off, cool, dry, heat, fan_only, auto. Fan: 1–5 + auto (currently auto). Swing list is a single empty string (cloud range). Target 21.5 °C, same 16–30 / 0.5 step, current 25.7 °C / 58%. Features: target temp, fan, swing — **no** turn-on/turn-off feature bits (those are added only on the local path). |
| `climate.bottom_reeme_nature_remo_east_room_daikin` | disabled by user | Registry only; not in states. Official Daikin entity is preferred for this room. |
| `remote.bottom_reeme_nature_remo_quads_duoair_dc` | `off` | Commands: オン, オフ, 風量アップ, 風量ダウン, 左右首振, 上下首振, 衣類乾燥. |
| `sensor.bottom_reeme_nature_remo_bottom_reeme_temperature` | 25.7 °C | device class temperature, measurement. Last updated 22:30 JST, consistent with 60 s cloud polling. |
| `sensor.bottom_reeme_nature_remo_bottom_reeme_humidity` | 58% | device class humidity, measurement. |
| `sensor.bottom_reeme_nature_remo_bottom_reeme_illuminance` | 0 | device class illuminance, **no unit**, plus attributes `raw_sensor_scale: 0-200` and a note that it is a relative scale. |
| `sensor.bottom_reeme_nature_remo_bottom_reeme_last_motion` | 21:54:13 JST | timestamp, diagnostic, hidden in the UI. |
| `binary_sensor.bottom_reeme_nature_remo_bottom_reeme_motion` | `off` | device class motion. Last motion 21:54:13 JST; sensor went off at 21:59:15 JST — the 5-minute window holds on live data. |
| `switch.bottom_reeme_living_room_fujitsu_oshirase` | `off` | config category; climate `oshirase` attribute is false, as expected. |

Not fork entities (do not count them in the "10"):

- `binary_sensor.bottom_reeme_nature_remo_motion` is a **template** helper on the same Remo device, not a second fork motion sensor.
- `update.nature_remo_update` (and the disabled pre-release switch) come from the Marketplace/HACS device, not this integration. No light entities: this account has no LIGHT appliances. `nature_remo.send_light_mode` is registered.

Device registry: one Nature Remo hub, "Bottom Reeme", model Remo/2.1.0, manufacturer Nature.

## Gaps versus core (the only places core is ahead)

1. **Rate-limit backoff.** Core waits until the API reset time. The fork retries every 60 s and only then raises a repair issue after three failures. Under a real 429 this can burn budget that core would spare. Not observed live tonight (no 429s were checked in a log; the main `home-assistant.log` is not on the config share, and `/api/error/all` is 404 on this HA).
2. **Illuminance device class.** Core's choice (no class, no unit) avoids a Home Assistant warning. The fork sets `device_class: illuminance` with no unit, which HA treats as inconsistent. The fork's extra attributes explaining the 0–200 scale are useful, but the device class should probably be dropped to match core.
3. **Unique IDs.** Different by design. A move to core needs a tested migration, not a simple swap.

These do not outweigh the fork-only features this house uses.

## Fork-only features (would be lost on core)

- Three climate entities, including the local Fujitsu IR path used by living-room automations.
- QUADS DuoAir remote (fan templates depend on it).
- Oshirase switch (local IR frames only).
- Motion binary sensor (5-minute window, verified live).
- Options, zeroconf discovery, diagnostics, light action.
- Reconfigure / reauth flows, repair issue for repeated 429s.

## Fork maintenance notes (not core regressions)

- Climate still implements the deprecated `temperature_unit`, `current_temperature`, and `target_temperature` properties. HA 2026.11 wants `native_*` equivalents; the old properties stop working in **2027.11**. Core has no climate, so this is fork homework, not a reason to switch.
- Cloud-only climates (Toshiba, and Daikin if re-enabled) do not advertise turn-on/turn-off features, even though `off` is in the mode list.
- Toshiba's swing list is `[""]` from the cloud range.
- Brands logo is still a quality-scale todo. `_remo._tcp` was not seen on the IoT VLAN earlier tonight; the Remo is on 192.0.2.10, which is the expected local host.
- HACS installed-version still says `c0f8df1`; ignore it until Marketplace metadata is refreshed.

## What migrating to core would lose

All three climates (including local Fujitsu IR), the QUADS remote, the oshirase switch, the motion binary sensor, options and discovery. Sensor entity IDs would change. Core would not add any meter sensors here (no meter on the account). The only real gains would be illuminance's cleaner device class and stricter 429 backoff.

## Open (optional, not required to close item 4)

- Drop the illuminance device class (keep the 0–200 note attributes).
- Use `retry_after` from `X-Rate-Limit-Reset` the way core does.
- Move climate to `native_temperature_unit` / `native_current_temperature` / `native_target_temperature` before 2027.11.
- Refresh the HACS/Marketplace version string so it no longer shows `c0f8df1`.

None of those block keeping the fork as the live integration.
