# Nature Remo - Home Assistant Custom Integration

⭐ If this integration helps you, please consider giving it a star on GitHub!

📄 日本語版のREADMEはこちら 👉 [README_ja.md](README_ja.md)

This is a custom integration for linking Nature Remo devices with Home Assistant.  
It enables you to control appliances like air conditioners and lights, and monitor temperature, humidity, and more directly in your smart home setup.

---

## ⚠️ Disclaimer
This is an **unofficial** integration and is not affiliated with Nature Inc. or Home Assistant.  
Please use this integration **at your own risk**.

---

## Features

- Control appliances (air conditioners, lights) registered to Nature Remo
- Retrieve temperature, humidity, illuminance, and motion sensor data
- Access smart meter data (consumption, generation, instant power) via Nature Remo E / E Lite
- Control lighting modes using custom service calls
- Send IR commands using remote entities created from defined signals
- Optional local (LAN) IR control of supported air conditioners via the Nature Remo local API

---

## Installation (via HACS)

Click the button below to easily add this repository to HACS.

[![Open your Home Assistant instance and open the repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=NaNaLinks&repository=homeassistant_nature_remo&category=integration)

1. Open HACS in Home Assistant
2. Click the menu (⋮) in the top right corner
3. Select "Custom repositories"
4. Add this repository URL:
   https://github.com/NaNaLinks/homeassistant_nature_remo  
   Category: Integration
5. Install "Nature Remo"
6. Restart Home Assistant

---

## Installation (Manual)

1. Download or clone this repository and place it in the following path:

```
<config directory>/custom_components/nature_remo/
```

2. Restart Home Assistant.

---

## Setup Instructions

1. Go to *Settings → Devices & Services → Add Integration* and search for `Nature Remo`
2. Enter your access token (API key) and integration name
   - You can issue an API token at [Nature Official Site](https://home.nature.global)
3. Your registered appliances will be automatically imported as entities

Nature Remo devices that advertise over mDNS (`_remo._tcp`) also show up as a discovered integration. For a new account you confirm setup with the same access token. If the Remo already belongs to a configured account, its stored local IP (the per-device Options field used by the local API) is updated automatically, usually without reloading the integration.

---

## Options

- You can set the update interval (in seconds)
  - Default: `60 seconds`

⚠️ Nature Remo Cloud API has rate limits.  
Setting a very short update interval may cause the integration to reach the API request limit.

---

## Supported Entities

| Type    | Description                                                        |
|---------|--------------------------------------------------------------------|
| climate | Control air conditioners (cooling, heating, dry)                   |
| light   | Control lights (on/off, mode selection)                            |
| sensor  | Temperature, humidity, illuminance, motion, power (buy/sell)      |
| remote  | Send infrared signals defined as "signals" for IR/AC/LIGHT types  |

*Additional entities may be supported in future updates.*

---

## Sample: Using Remote Entities

This integration supports `remote` entities generated from Nature Remo's defined `signals`. These entities allow you to send IR commands directly from Home Assistant.

### Example: Service Call

You can call a signal like this using `remote.send_command`:

```yaml
service: remote.send_command
target:
  entity_id: remote.living_room_remote  # Your remote entity ID
data:
  command: "Power On"  # The name of the signal as defined in Remo
```

---

## External Temperature and Humidity Sensors

You can now configure external temperature and humidity sensors for each device.

By selecting entities from Home Assistant settings, the climate device will use the specified sensors instead of the default values provided by Nature Remo.

### How it works

- Open the integration settings from Home Assistant
- Select a device
- Choose temperature and humidity entities from available sensors
- Save the configuration

Once configured, the selected external sensors will be used for:

- Displaying temperature and humidity in the climate entity
- Providing more accurate environmental data for air conditioner control

### Notes

- If no external sensors are configured, the integration will continue to use the default values from Nature Remo
- Any sensor entity with appropriate temperature or humidity values can be used

---

## Local IR control (optional, experimental)

Air conditioners can be controlled **directly over the LAN** through the Nature Remo
local API (`POST http://<remo-ip>/messages`) instead of the cloud. The integration
encodes the complete AC state itself and sends it as a raw IR signal, so commands
are fast, work without internet access, and are not affected by cloud rate limits
or by cloud-side validation of values such as the temperature step.

Currently supported local IR protocols:

| Protocol          | Air conditioners                                                      |
|-------------------|-----------------------------------------------------------------------|
| `fujitsu_arrff2j` | Fujitsu General (nocria) using the AR-RFF2J remote (AEHA, 16-byte frame) |

### Setup

1. Give the Nature Remo a fixed IP address (DHCP reservation) on your router.
2. *Settings → Devices & Services → Nature Remo → Configure*:
   - `<Remo name> : IP Address` – the Remo's IP, e.g. `192.0.2.10`
     (a bare host or `http://host` both work).
   - `Nature Remo <AC name> : Local IR protocol (none = cloud)` – choose `fujitsu_arrff2j`.
   - Optional: `<Remo name> : Detect remote presses via local API (poll /messages)` (default off, see below).
3. Reload the integration (⋮ → Reload) or restart Home Assistant.

Nature Remo nano does not offer the local API.

### Behaviour

- Each change (mode, temperature, fan, swing, on/off) sends **one full-state frame**
  with a ~3 s timeout. The *power-on* bit is set only when turning on from off.
- If the local send fails (timeout, connection error, non-2xx), the command is sent through
  the **cloud API** instead and a warning is logged.
- Temperature step is 0.5 °C (16–30 °C; cooling 18–30 °C). Modes: off, cool, heat, dry, auto
  (fan-only cannot be expressed by this protocol).
- The state is **optimistic** (IR has no feedback) and is restored after a restart.
  Because local sends never reach the Nature cloud, cloud AC settings are ignored unless
  they change (e.g. you used the Nature app), and are also ignored for 60 s after a local send.
- Extra attributes on the climate entity: `local_protocol`, `local_host`,
  `last_command_path` (`local`, `cloud` or `remote_ir`), `last_local_error`, `last_remote_ir`.

### Detecting physical remote presses (optional)

When enabled, the integration polls `GET /messages` every 2 s. The Remo keeps only the
**last** IR signal it received, without timestamp, so a press is detected when that signal
changes and decodes to a valid frame. Limitations:

- The Remo must be able to *see* the remote's IR; place it accordingly.
- Several presses within one poll interval: only the last one is seen (the protocol always
  carries the full state, so the final state is still correct). Repeating the exact same
  press is not detectable (harmless, the state is unchanged).
- If more than one AC on the same Remo uses the same protocol the press cannot be attributed
  and is ignored. ACs of the same type elsewhere in the house can still be "overheard".
- The first poll after startup is only used as a baseline.

---

## Setup fields

| Field | Required | What it is |
|---|---|---|
| Name | no | Title of the integration entry (default "Nature Remo"). |
| Access token | yes | Cloud access token from https://home.nature.global. It is checked before setup finishes; a wrong token shows "The access token was rejected". |

Each Nature account can be added once. If the token is revoked later, Home Assistant shows a **Reconfigure / re-authenticate** prompt: paste a new token for the same account and the integration reloads by itself. You can also change the token any time from the integration's ⋮ menu → **Reconfigure**.

## Options (Configure)

| Option | Default | What it does |
|---|---|---|
| Update interval (seconds) | 60 | How often the cloud is polled. Each poll uses 2 requests; Nature allows 30 requests per 5 minutes per token. |
| *Remo*: IP address | empty | LAN address of a Remo. Needed only for local control. |
| *Remo*: external temperature / humidity sensor | empty | Use another Home Assistant sensor as the AC's current temperature / humidity. |
| *Remo*: detect remote presses via local API | off | Polls the Remo's local `/messages` to follow physical remote presses. |
| *AC*: local IR protocol | none | `fujitsu_arrff2j` sends AC commands over the LAN instead of the cloud. |

## Actions

`nature_remo.send_light_mode` sends a button (`on`, `night`, `bright-up`, ...) to a Nature Remo light and returns `{status, appliance_id}`. It fails with a clear error if the entity is not a Nature Remo light or the mode is not one the light supports.

## Diagnostics

Settings → Devices & services → Nature Remo → ⋮ → **Download diagnostics**. The token, serial numbers, MAC addresses, location and Remo IP addresses are redacted.

## Removing the integration

1. Settings → Devices & services → Nature Remo → ⋮ → **Delete**.
2. If installed with HACS, remove it in HACS; if installed manually, delete `custom_components/nature_remo`.
3. Restart Home Assistant. Optionally revoke the access token at https://home.nature.global.

## Removed in 0.4.0: Qrio lock

The read-only Qrio Lock entity was removed because the Nature Remo API cannot report or control the lock. Leftover lock entities are deleted automatically on the next start.


## How data is updated

The integration polls the Nature Remo **cloud** API on a timer (default 60 seconds, changeable under *Configure*). Each poll makes two requests (`GET /1/devices` and `GET /1/appliances`). Nature allows about 30 requests per 5 minutes per token, so a 60-second interval stays within that limit.

If a poll fails (network error, HTTP 429, or other cloud error), climate, light, sensor and remote entities are marked **unavailable** and a warning is logged. When the cloud recovers they become available again. A climate entity that is set to local IR control stays available so you can still send commands over the LAN; those commands fall back to the cloud only if the local send itself fails.

Optional local IR polling (`GET http://<remo>/messages` every 2 seconds) is separate from the cloud poll and is only used to follow physical remote presses.

## Supported devices

- Nature Remo, Remo mini and Remo E / E Lite, registered to a Nature account
- Air conditioners, lights and IR appliances registered on those Remo units
- Optional local IR control of Fujitsu General (nocria) air conditioners that use the AR-RFF2J remote, via the Remo's local API
- Nature Remo nano does not offer the local API

This integration does not control Qrio locks; that placeholder entity was removed in 0.4.0.

## Supported functions

- Climate: mode, target temperature, fan and swing (when the appliance reports them); current temperature and humidity from the Remo or from an external Home Assistant sensor
- Light: on/off and mode buttons, plus the `nature_remo.send_light_mode` action
- Remote: send named IR signals defined on the Nature Remo appliance
- Sensors: temperature, humidity, illuminance, motion (binary + last-detected time), and smart-meter buy/sell/instant power (Remo E / E Lite)
- Optional local LAN IR for supported Fujitsu ACs, including an お知らせ (notification beep) toggle

## Examples

Turn the living-room AC to 24 °C cool:

```yaml
action: climate.set_temperature
target:
  entity_id: climate.nature_remo_living_ac
data:
  hvac_mode: cool
  temperature: 24
```

Send a named IR signal:

```yaml
action: remote.send_command
target:
  entity_id: remote.nature_remo_tv
data:
  command: "Power On"
```

Set a light to night mode:

```yaml
action: nature_remo.send_light_mode
data:
  entity_id: light.nature_remo_ceiling
  mode: night
```

## Use cases

- Drive an air conditioner from Home Assistant automations (presence, schedules, or a comfort controller) using the climate entity
- Keep using a physical Fujitsu remote, with the climate entity following those presses when local `/messages` polling is enabled
- Read room temperature, humidity, illuminance and motion from a Remo that is already on the wall, without extra sensors
- Track household electricity from a Nature Remo E / E Lite smart meter
- Fire a learned IR signal (TV, fan, circulator) from a dashboard button or an automation

## Known limitations

- The Nature Remo cloud allows about 30 requests per 5 minutes per token. A short update interval will hit HTTP 429; the integration then marks cloud entities unavailable and raises a repair issue if 429s keep happening.
- Local IR encoding is only implemented for the Fujitsu AR-RFF2J remote. Other ACs stay on the cloud API.
- Local IR is optimistic: the Remo does not report whether the AC received the frame. Cloud settings are ignored for 60 seconds after a local send, because the cloud never sees those commands.
- New appliances added in the Nature app appear on the next poll; a reload is not required.
- Zeroconf discovery (`_remo._tcp`) fills in a Remo's LAN address when the device advertises on the same network as Home Assistant. If it does not appear, enter the IP under *Configure*.
- Illuminance is Nature's relative 0–200 scale, not lux.
- Default friendly names are `{device} {entity}`. A leading device-name prefix is stripped from appliance nicknames, so a Remo named Living and an AC named Living AC show as `Living AC`, not `Living Living AC`. Existing entity ids, including custom `bottom_reeme_*` ids, do not change.

## Troubleshooting

| Symptom | What to try |
|---|---|
| Setup says the token was rejected | Create a new token at https://home.nature.global and use *Reconfigure*, or the re-authentication prompt, with a token for the **same** Nature account. |
| Entities show as unavailable | Check internet access to `api.nature.global`, and that you have not hit the rate limit. Increase the update interval under *Configure* if 429 errors appear in the log. |
| Local IR does nothing | Confirm the Remo's IP under *Configure*, that the protocol is `fujitsu_arrff2j`, and that the Remo is not a nano. A warning is logged when the integration falls back to the cloud. |
| Climate ignores the physical remote | Enable *Detect remote presses via local API*, place the Remo where it can see the remote, and make sure only one AC on that Remo uses the same local protocol. |
| Diagnostics needed | *Settings → Devices & services → Nature Remo → ⋮ → Download diagnostics*. Tokens, serials, MACs, location and Remo IPs are redacted. |

## Author

- Author: [@nanosns](https://github.com/nanosns) (NaNaRin)
- Project: [@NaNaLinks](https://github.com/NaNaLinks)
- Socials: [note](https://note.com/nanomana)

---

## License

MIT License