# Core nature_remo vs this fork (live install, 2026-12-03)

Status: code-level comparison only. A side-by-side run against the cloud was NOT done: the Nature Remo token is not readable over the HA API/websocket (config entry data is not exposed), and reading it from HA storage was ruled out. A scratch HA (homeassistant 2026.11.3, Python 3.14) was prepared on the box but never started. No cloud calls were made.

Live install: fork HEAD 0402c99 (manifest 0.4.0) on HA 2026.11.3, 20:43 JST. Backup: HA backup bcf64828 "pre-nature-remo-fork-20261203"; old files in /root/backups/ha/nature-remo-fork-20261203/.

## What core 2026.11.3 provides (sensor platform only, cloud only)
- Per Remo: temperature, humidity, illuminance (no unit, no device class), last motion (timestamp).
- Smart meter: instantaneous power, imported and exported energy.
- Unique ids: <device_id>_temperature / _humidity / _illuminance / _last_motion; <appliance_id>_<key>.
- Config flow: token only. No options, no discovery, no diagnostics, no services. Bronze quality scale.

## What the fork provides
- Everything above for the Remo sensors (unique ids differ: nature_remo_sensor_<id>_te/_hu/_il, <id>_last_motion), plus a motion binary_sensor (<device_id>_motion).
- climate (AC, cloud and local IR for the Fujitsu), remote (IR signals), light, oshirase switch.
- zeroconf discovery, options flow, diagnostics, send_light_mode action.
- Smart meter: not exposed as entities (no meter on this account).

## Live entities (10)
climate x3 (Daikin disabled by user, Fujitsu, Toshiba), remote x1, sensor x4 (temperature, humidity, illuminance, last motion), binary_sensor motion, switch oshirase. All available after restart.

## What migrating to core would lose
climate x3 (including the local Fujitsu IR path used by automations), the QUADS remote used by the fan templates, the oshirase switch, the motion binary sensor, options and discovery. Entity ids would change (different unique ids), breaking automations and dashboards that use the sensors and climates. Core would add only smart-meter energy sensors (none here) and rate-limit back-off.

## Differences worth knowing
- Illuminance: fork reports device class illuminance with no unit (HA logs a warning); core deliberately has no class or unit.
- Motion: fork binary sensor is on for 5 minutes after the last event; core has only the timestamp.
- Fork logs deprecated climate temperature attributes (stop working in HA 2027.11).

## Open
Run a live side-by-side with a token supplied by Evan (or a mock cloud), then compare states and attributes.
