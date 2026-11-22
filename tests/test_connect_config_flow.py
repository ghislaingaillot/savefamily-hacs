"""The Connect config flow against a fake Connect gateway: menu, password, emailed code, reauth."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.savefamily.const import (
    BACKEND_CLASSIC,
    BACKEND_CONNECT,
    CONF_BACKEND,
    CONF_CODE,
    CONF_LOGINNAME,
    CONF_PASSWORD,
    CONF_REFRESH_TOKEN,
    CONF_RESEND,
    DOMAIN,
)

from .test_connect import _setup, make_connect_entry, mock_gateway, mock_login

EMAIL = "Parent@Example.com"


def _calls(aioclient_mock: AiohttpClientMocker, path: str) -> int:
    return sum(1 for call in aioclient_mock.mock_calls if call[1].path.endswith(path))


async def _start(hass: HomeAssistant) -> dict[str, Any]:
    """Open the flow and pick Connect in the menu."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    return await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": BACKEND_CONNECT})


async def _to_code_step(hass: HomeAssistant) -> dict[str, Any]:
    result = await _start(hass)
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_LOGINNAME: EMAIL, CONF_PASSWORD: "secret"}
    )


async def test_menu_offers_both_backends(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})

    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == [BACKEND_CONNECT, BACKEND_CLASSIC]


async def test_login_with_the_emailed_code_creates_the_entry(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock)
    mock_login(aioclient_mock)

    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "connect"

    result = await _to_code_step(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "connect_code"
    assert result["description_placeholders"] == {"email": EMAIL, "method": "email"}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_CODE: " 123456 "})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"SaveFamily Connect ({EMAIL})"
    # The password is not stored; the entry setup has already rotated the login's refresh token.
    entry = result["result"]
    assert entry.unique_id == f"{BACKEND_CONNECT}:{EMAIL.lower()}"
    assert set(entry.data) == {CONF_BACKEND, CONF_LOGINNAME, CONF_REFRESH_TOKEN}
    assert entry.data[CONF_BACKEND] == BACKEND_CONNECT
    assert entry.data[CONF_LOGINNAME] == EMAIL
    assert entry.state is ConfigEntryState.LOADED


@pytest.mark.parametrize(("status", "error"), [(401, "connect_invalid_auth"), (500, "cannot_connect")])
async def test_rejected_password_shows_an_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int, error: str
) -> None:
    mock_login(aioclient_mock, login_status=status)

    result = await _to_code_step(hass)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "connect"
    assert result["errors"] == {"base": error}


async def test_wrong_code_can_be_retried(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_login(aioclient_mock, code_status=400)
    result = await _to_code_step(hass)

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_CODE: "000000"})
    assert result["step_id"] == "connect_code"
    assert result["errors"] == {"base": "invalid_code"}

    mock_gateway(aioclient_mock)
    mock_login(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_CODE: "123456"})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_empty_code_is_refused_without_asking_the_server(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_login(aioclient_mock)
    result = await _to_code_step(hass)

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_CODE: "  "})

    assert result["errors"] == {"base": "invalid_code"}
    assert _calls(aioclient_mock, "/auth/twofa/login") == 0


async def test_send_me_a_new_code(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_gateway(aioclient_mock)
    mock_login(aioclient_mock)
    result = await _to_code_step(hass)

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_RESEND: True})

    # The password kept in memory starts a new login, and the server emails a new code.
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "connect_code"
    assert not result["errors"]
    assert _calls(aioclient_mock, "/auth/login") == 2
    assert _calls(aioclient_mock, "/auth/2fa/request-code") == 2

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_CODE: "654321"})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_same_account_twice_is_refused(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    # The existing entry's unique id is the lowercased email.
    entry = make_connect_entry()
    entry.add_to_hass(hass)
    mock_login(aioclient_mock)

    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_LOGINNAME: "PARENT@example.com", CONF_PASSWORD: "secret"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert _calls(aioclient_mock, "/auth/login") == 0


async def test_reauth_with_a_new_code(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    # The stored refresh token is rejected: the entry asks to log in again.
    mock_gateway(aioclient_mock, refresh_status=401)
    entry = await _setup(hass)
    (flow,) = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == SOURCE_REAUTH

    result = await hass.config_entries.flow.async_configure(flow["flow_id"])
    assert result["step_id"] == "reauth_confirm"

    mock_gateway(aioclient_mock)
    mock_login(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PASSWORD: "secret"})
    assert result["step_id"] == "connect_code"
    assert result["description_placeholders"]["email"] == "parent@example.com"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_CODE: "123456"})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    # The login's token was stored, then rotated by the reloaded entry.
    assert _calls(aioclient_mock, "/auth/twofa/login") == 1
    assert entry.data[CONF_REFRESH_TOKEN] == "rotated"
    assert entry.state is ConfigEntryState.LOADED
