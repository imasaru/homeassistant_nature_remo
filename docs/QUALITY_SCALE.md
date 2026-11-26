# Integration Quality Scale: where this fork stands

Checked on 2026-11-26 against the 54 rules listed at
https://developers.home-assistant.io/docs/core/integration-quality-scale/rules.
The machine-readable version is `custom_components/nature_remo/quality_scale.yaml`.

**Honest tier today: below Bronze**, only because `brands` is still open. All other Bronze rules and all Silver rules are done (coverage target remains the Gold 95% bar). All Gold rules are done: last-motion (the noisy diagnostic timestamp) is disabled by default; other entities stay enabled.

Entity unique ids are unchanged on purpose, so the renamed `bottom_reeme_*` entity ids keep working. Friendly names follow has-entity-name: `{device} {entity}`, with a leading device-name prefix stripped from appliance nicknames (Living + Living AC → `Living AC`, not `Living Living AC`).

## Bronze (18 done, 1 todo, 2 exempt)

| Rule | Status | Notes |
|---|---|---|
| `action-setup` | done | send_light_mode is registered once in async_setup. |
| `appropriate-polling` | done | 60 s default (2 cloud calls per poll, within Nature's 30 requests / 5 min), user-adjustable in options. |
| `brands` | todo | No logo/icon in home-assistant/brands custom_integrations yet. |
| `common-modules` | done | entity.py provides NatureRemoBaseEntity / NatureRemoCoordinatorEntity. has_entity_name is set on the base. |
| `config-flow` | done | UI setup with token check, data_description, token in data and settings in options. |
| `config-flow-test-coverage` | done | tests/test_config_flow.py: success, each error with recovery, duplicates, reauth, reconfigure. |
| `dependency-transparency` | done | Only aiohttp, which Home Assistant ships. |
| `docs-actions` | done | README 'Actions' section. |
| `docs-conditions` | exempt | The integration provides no conditions. |
| `docs-high-level-description` | done | README describes Nature Remo and what the integration controls. |
| `docs-installation-instructions` | done | README has HACS and manual install steps. |
| `docs-removal-instructions` | done | README 'Removing the integration' section. |
| `docs-triggers` | exempt | The integration provides no triggers. |
| `entity-event-setup` | done | Listeners use async_on_remove or CoordinatorEntity; light action map cleared on removal. |
| `entity-unique-id` | done | All entities set unique ids (nature_remo_<platform>_<appliance_id>); unchanged by this branch. |
| `has-entity-name` | done | Set on NatureRemoBaseEntity. Unique ids unchanged; existing entity ids including bottom_reeme_* stay. |
| `runtime-data` | done | entry.runtime_data holds the API client and coordinator; hass.data is no longer used. |
| `test-before-configure` | done | Config flow calls GET /1/users/me before creating the entry. |
| `test-before-setup` | done | Setup checks the token: rejected -> ConfigEntryAuthFailed (reauth), unreachable -> ConfigEntryNotReady. |
| `unique-config-entry` | done | Nature account id is the entry unique id; old entries are matched by token and adopt the id on next setup. |

## Silver (10 done, 0 todo, 0 exempt)

| Rule | Status | Notes |
|---|---|---|
| `action-exceptions` | done | Entity actions raise HomeAssistantError / ServiceValidationError on bad input and cloud failures. |
| `config-entry-unloading` | done | Platforms unload; climate local poller cancelled on unload; tested. |
| `docs-configuration-parameters` | done | README 'Options (Configure)' section. |
| `docs-installation-parameters` | done | README 'Setup fields' section. |
| `entity-unavailable` | done | Cloud-only entities follow coordinator last_update_success; local climate stays available for LAN IR. |
| `integration-owner` | done | codeowners: @nanosns (upstream), @imasaru (fork). |
| `log-when-unavailable` | done | Coordinator logs failures and recovery; repeated HTTP 429 opens a repair issue. |
| `parallel-updates` | done | 1 on command platforms, 0 on sensor. |
| `reauthentication-flow` | done | reauth_confirm step, refuses a token from a different account. |
| `test-coverage` | done | Scenario tests in tests/SCENARIOS.md plus unit tests; Gold bar is 95%. |

## Gold (21 done, 0 todo, 0 exempt)

| Rule | Status | Notes |
|---|---|---|
| `devices` | done | Entities attach to Remo / appliance devices via device_info. |
| `diagnostics` | done | diagnostics.py, token, serials, MACs, location and Remo IPs redacted. |
| `discovery` | done | Zeroconf `_remo._tcp.local.` in the manifest; confirm flow for a new Remo; known Remo updates the stored IP. Rechecked 2026-11-26 19:01 JST / Asia/Tokyo on 198.51.100.0/24 (HA LAN): no `_remo._tcp`. The configured Remo (Bottom Reeme) is stored at 192.0.2.10; that VLAN is not reachable for unicast or mDNS from the HA LAN, so the advertisement was not confirmed on the Remo's subnet. |
| `discovery-update-info` | done | Discovered IPs update options and any live NatureRemoLocalAPI.host in place; reload only when a protocol is set but no live client existed. |
| `docs-data-update` | done | README 'How data is updated'. |
| `docs-examples` | done | README 'Examples'. |
| `docs-known-limitations` | done | README 'Known limitations'. |
| `docs-supported-devices` | done | README 'Supported devices'. |
| `docs-supported-functions` | done | README 'Supported functions'. |
| `docs-troubleshooting` | done | README 'Troubleshooting'. |
| `docs-use-cases` | done | README 'Use cases'. |
| `dynamic-devices` | done | Coordinator listeners add entities for appliances that appear after setup; unique ids are not regenerated. |
| `entity-category` | done | Oshirase is CONFIG; last-motion is DIAGNOSTIC. |
| `entity-device-class` | done | Sensors already had classes; last-motion is now timestamp. |
| `entity-disabled-by-default` | done | last-motion (the noisy diagnostic timestamp) is disabled by default; other entities stay enabled. Existing last-motion registry rows keep their entity_id and stay enabled. |
| `entity-translations` | done | Sensors and motion use translation_key; en/ja strings are in strings.json and translations/. |
| `exception-translations` | done | Setup, the light action and entity actions use translated errors. |
| `icon-translations` | done | icons.json for the oshirase switch. |
| `reconfiguration-flow` | done | reconfigure step replaces the token in place. |
| `repair-issues` | done | Repair issue after three consecutive HTTP 429 polls, cleared on recovery. |
| `stale-devices` | done | async_remove_config_entry_device; retired lock entities are still removed on setup. |

## Platinum (3 done, 0 todo, 0 exempt)

| Rule | Status | Notes |
|---|---|---|
| `async-dependency` | done | The client is in-tree and fully asyncio (aiohttp). |
| `inject-websession` | done | NatureRemoAPI takes Home Assistant's shared aiohttp session. |
| `strict-typing` | done | mypy --strict (mypy.ini, py.typed) covers the package; tests/test_typing.py enforces it. |

## Next steps, in order

0. Submit a logo/icon to home-assistant/brands (custom_integrations/nature_remo) to close the last Bronze rule (`brands`).
1. Rechecked `_remo._tcp` on the Home Assistant LAN (198.51.100.0/24) at 19:01 JST / Asia/Tokyo on 2026-11-26: still no advertisement (same as 2026-11-13). The Remo's stored address is 192.0.2.10; confirm on 192.0.2.0/24 when a host on that VLAN is available. Discovery code is already on this branch.

Note: main (the お知らせ toggle in switch.py and the Fujitsu footer fixes, identical to the live copy) is merged into this branch, so the toggle and encoder behave exactly as live.

## Removed: Qrio lock platform (2026-11-13)

The Phase 1 read-only lock entity for the Qrio Lock (Q-SL2) was removed: the Nature Remo API does not report or control the lock, so it was only a placeholder. `lock.py`, its `PLATFORMS` entry and the coordinator's lock parsing are gone. On the first setup after upgrading, any leftover `lock.*` entities of this integration are deleted from the entity registry. **When deployed, the existing `lock.bottom_reeme_*` entity disappears**; remove it from dashboards and automations first.
