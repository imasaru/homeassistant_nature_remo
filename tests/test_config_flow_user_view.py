"""Adding, discovering and re-authenticating an account, end to end.

Only the Nature cloud HTTP boundary is faked, so these tests also prove the
token the user typed is the one sent to the cloud. Diagnostics are checked
for what a user may safely paste into an issue.
"""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nature_remo.const import DOMAIN
from custom_components.nature_remo.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .http_boundary import NatureHTTP, install_session
from .test_discovery import INSTANCE, _info, _start_discovery
from .test_scenarios import _setup_loaded


def _bearer_tokens(http: NatureHTTP) -> list[str]:
    return [
        headers.get("Authorization", "")
        for url, headers in http.get_headers
        if url.endswith("/users/me")
    ]


async def _user_flow(hass: HomeAssistant, http: NatureHTTP, user_input: dict[str, Any]) -> Any:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with install_session(http):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input
        )
        await hass.async_block_till_done()
    return result


async def test_user_flow_checks_and_stores_the_trimmed_token_typed(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()

    result = await _user_flow(hass, http, {CONF_API_KEY: "  tok-abc  "})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert _bearer_tokens(http)[0] == "Bearer tok-abc"
    assert result["data"] == {CONF_API_KEY: "tok-abc"}
    assert result["result"].unique_id == "user-123"


@pytest.mark.parametrize(
    ("typed_name", "nickname", "title"),
    [
        ("Holiday house", "Home", "Holiday house"),
        (None, "Home", "Home"),
        (None, None, "Nature Remo"),
    ],
    ids=["typed-name", "account-nickname", "default"],
)
async def test_user_flow_title_prefers_typed_name_then_nickname(
    hass: HomeAssistant, typed_name: str | None, nickname: str | None, title: str
) -> None:
    http = NatureHTTP()
    http.user = {"id": "user-123", **({"nickname": nickname} if nickname else {})}
    user_input: dict[str, Any] = {CONF_API_KEY: "tok"}
    if typed_name is not None:
        user_input[CONF_NAME] = typed_name
    else:
        user_input[CONF_NAME] = ""

    result = await _user_flow(hass, http, user_input)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == title


async def test_user_flow_error_keeps_the_typed_name_and_offers_the_form_again(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    http.cloud_get_status = 401

    result = await _user_flow(
        hass, http, {CONF_NAME: "Holiday house", CONF_API_KEY: "bad"}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "invalid_auth"}
    fields = {str(key): key for key in result["data_schema"].schema}
    assert set(fields) == {CONF_NAME, CONF_API_KEY}
    assert fields[CONF_NAME].description == {"suggested_value": "Holiday house"}


async def test_user_flow_same_token_as_a_legacy_entry_aborts_before_the_cloud(
    hass: HomeAssistant,
) -> None:
    MockConfigEntry(domain=DOMAIN, data={CONF_API_KEY: "tok"}).add_to_hass(hass)
    http = NatureHTTP()

    result = await _user_flow(hass, http, {CONF_API_KEY: " tok "})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert _bearer_tokens(http) == []


async def test_discovered_remo_is_listed_with_its_name_and_address(
    hass: HomeAssistant,
) -> None:
    await _start_discovery(hass)

    flows = hass.config_entries.flow.async_progress()

    assert len(flows) == 1
    assert flows[0]["context"]["title_placeholders"] == {
        "name": INSTANCE,
        "host": "203.0.113.50",
    }


@pytest.mark.parametrize(
    ("nickname", "title"),
    [("Home", "Home"), (None, INSTANCE)],
    ids=["account-nickname", "discovered-name"],
)
async def test_discovery_confirm_checks_the_typed_token_and_titles_the_entry(
    hass: HomeAssistant, nickname: str | None, title: str
) -> None:
    http = NatureHTTP()
    http.user = {"id": "user-123", **({"nickname": nickname} if nickname else {})}
    result = await _start_discovery(hass, _info())

    with install_session(http):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: " tok-z "}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == title
    assert _bearer_tokens(http)[0] == "Bearer tok-z"


async def test_discovery_confirm_with_an_existing_token_aborts_before_the_cloud(
    hass: HomeAssistant,
) -> None:
    MockConfigEntry(domain=DOMAIN, data={CONF_API_KEY: "tok"}).add_to_hass(hass)
    http = NatureHTTP()
    result = await _start_discovery(hass, _info())

    with install_session(http):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: "tok"}
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert _bearer_tokens(http) == []


@pytest.mark.parametrize("source", ["reauth", "reconfigure"])
async def test_token_replacement_form_names_the_entry_and_checks_the_new_token(
    hass: HomeAssistant, source: str
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, title="Holiday house", unique_id="user-123",
        data={CONF_API_KEY: "old"},
    )
    entry.add_to_hass(hass)
    http = NatureHTTP()

    if source == "reauth":
        result = await entry.start_reauth_flow(hass)
        assert result["step_id"] == "reauth_confirm"
    else:
        result = await entry.start_reconfigure_flow(hass)
        assert result["step_id"] == "reconfigure"
    assert result["description_placeholders"] == {"name": "Holiday house"}
    assert [str(key) for key in result["data_schema"].schema] == [CONF_API_KEY]

    with install_session(http):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: " new-tok "}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == f"{source}_successful"
    assert _bearer_tokens(http)[0] == "Bearer new-tok"
    assert entry.data[CONF_API_KEY] == "new-tok"


async def test_reauth_accepts_a_cloud_reply_without_an_account_id(
    hass: HomeAssistant,
) -> None:
    """No id to compare means no wrong-account refusal; the id stays."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="user-123", data={CONF_API_KEY: "old"}
    )
    entry.add_to_hass(hass)
    http = NatureHTTP()
    http.user = {"nickname": "Home"}

    result = await entry.start_reauth_flow(hass)
    with install_session(http):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: "new"}
        )
        await hass.async_block_till_done()

    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_API_KEY] == "new"
    assert entry.unique_id == "user-123"


async def test_diagnostics_show_the_setup_but_hide_tokens_and_ips(
    hass: HomeAssistant,
) -> None:
    http = NatureHTTP()
    entry = await _setup_loaded(hass, http, title="Holiday house")
    hass.config_entries.async_update_entry(
        entry, options={"some-device": "198.51.100.50", "update_interval": 60}
    )

    diag = await async_get_config_entry_diagnostics(hass, entry)

    assert diag["entry"]["title"] == "Holiday house"
    assert diag["entry"]["version"] == 1
    assert diag["entry"]["data"] == {CONF_API_KEY: "**REDACTED**"}
    assert diag["entry"]["options"] == {
        "some-device": "**REDACTED**",
        "update_interval": 60,
    }
    coordinator = diag["coordinator"]
    assert coordinator["update_interval"] == "0:01:00"
    assert set(coordinator["aircons"]) == {"ac1"}
    assert set(coordinator["lights"]) == {"li1"}
    assert set(coordinator["ir_remotes"]) == {"ac1", "li1", "ir1"}
    assert set(coordinator["smart_meters"]) == {"sm1"}
    assert set(coordinator["devices"]) == {"dev1"}
    assert "tok" not in str(diag)
