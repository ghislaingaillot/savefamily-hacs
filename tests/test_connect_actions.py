"""Actions on targets that include Connect watches."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.savefamily.const import (
    ATTR_NUMBERS,
    ATTR_PHONE_NUMBER,
    DOMAIN,
    SERVICE_CALL_BACK,
    SERVICE_SET_SOS_NUMBERS,
)
from custom_components.savefamily.core.protocol import COMMAND_CALL_BACK

from .conftest import FakeApi, make_entry
from .test_connect import DID, _setup, _state, mock_gateway


async def _setup_mixed(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, **gateway) -> tuple[dict, str]:
    """A Classic and a Connect account, with Classic watch 111 and Connect watch DID in one area."""
    classic = make_entry("parent@example.com")
    classic.add_to_hass(hass)
    assert await hass.config_entries.async_setup(classic.entry_id)
    mock_gateway(aioclient_mock, **gateway)
    await _setup(hass)
    device_reg = dr.async_get(hass)
    devices = {did: device_reg.async_get_device(identifiers={(DOMAIN, did)}) for did in ("111", DID)}
    area = ar.async_get(hass).async_create("Kids")
    for device in devices.values():
        device_reg.async_update_device(device.id, area_id=area.id)
    return devices, area.id


def _commands(aioclient_mock: AiohttpClientMocker) -> list:
    return [call[2] for call in aioclient_mock.mock_calls if call[1].path.endswith("/commands")]


async def test_classic_action_on_an_area_skips_connect_watches(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, api: FakeApi
) -> None:
    devices, area_id = await _setup_mixed(hass, aioclient_mock)

    # The Connect watch is skipped: the action reaches the Classic one (whose fake settings never load).
    with pytest.raises(HomeAssistantError, match="Settings of watch 111"):
        await hass.services.async_call(
            DOMAIN, SERVICE_SET_SOS_NUMBERS, {"area_id": area_id, ATTR_NUMBERS: ["+33639980001"]}, blocking=True
        )

    # Named in the target, a Connect watch makes the action fail, as does an area with only Connect watches.
    dr.async_get(hass).async_update_device(devices["111"].id, area_id=None)
    for target in (
        {"device_id": [devices["111"].id, devices[DID].id]},
        {"entity_id": _state(hass, "sensor", "battery").entity_id},
        {"area_id": area_id},
    ):
        with pytest.raises(HomeAssistantError, match="not supported on SaveFamily Connect"):
            await hass.services.async_call(
                DOMAIN, SERVICE_SET_SOS_NUMBERS, {**target, ATTR_NUMBERS: ["+33639980001"]}, blocking=True
            )


@pytest.mark.parametrize(
    ("command_types", "expected"),
    [(["SPY_CALL", "CALL"], "SPY_CALL"), (["CALL"], "CALL")],
    ids=["spy call", "call"],
)
async def test_call_back_reaches_classic_and_connect_watches(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, api: FakeApi, command_types: list[str], expected: str
) -> None:
    _, area_id = await _setup_mixed(
        hass, aioclient_mock, capabilities={"commands": {"enabled": True, "types": command_types}}
    )

    await hass.services.async_call(
        DOMAIN, SERVICE_CALL_BACK, {"area_id": area_id, ATTR_PHONE_NUMBER: "+33639980001"}, blocking=True
    )

    assert api.commands == [("parent@example.com", "111", COMMAND_CALL_BACK)]
    assert _commands(aioclient_mock) == [
        {"device": DID, "command": expected, "data": {"phone_number": "+33639980001"}}
    ]


async def test_call_back_on_a_connect_watch_without_calls_fails(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, api: FakeApi
) -> None:
    devices, _ = await _setup_mixed(
        hass, aioclient_mock, capabilities={"commands": {"enabled": True, "types": ["FIND_DEVICE"]}}
    )

    with pytest.raises(HomeAssistantError, match="does not support this command"):
        await hass.services.async_call(
            DOMAIN, SERVICE_CALL_BACK, {"device_id": devices[DID].id, ATTR_PHONE_NUMBER: "+33639980001"}, blocking=True
        )
    assert not _commands(aioclient_mock)
