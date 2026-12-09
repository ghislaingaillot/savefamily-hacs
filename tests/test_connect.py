"""The Connect backend against a fake Connect gateway: session, positions and unexpected answers."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from custom_components.savefamily.connect.client import (
    API_BASE,
    SaveFamilyConnectClient,
    SaveFamilyConnectCodeError,
)
from custom_components.savefamily.const import (
    BACKEND_CONNECT,
    CONF_BACKEND,
    CONF_LOGINNAME,
    CONF_REFRESH_TOKEN,
    DOMAIN,
    EVENT_ALARM,
)
from custom_components.savefamily.core.protocol import (
    SaveFamilyAuthError,
    SaveFamilyError,
    SaveFamilyHTTPError,
    SaveFamilyResponseError,
)

DID ="860000000000001"
DEVICE_ID = "device-1"
POSITION = {"latitude": 48.85, "longitude": 2.35, "hpe": 20, "steps": 1200, "positionDate": 1_700_000_000_000}


def mock_gateway(
    aioclient_mock: AiohttpClientMocker,
    *,
    position: Any = POSITION,
    refresh_status: int = 200,
    last_connection: int | None = None,
    capabilities: dict[str, Any] | None = None,
    alerts: list[dict[str, Any]] = (),
    alerts_status: int = 200,
    contact_lists: list[dict[str, Any]] = (),
    dnd: dict[str, Any] | None = None,
    geofences: list[dict[str, Any]] = (),
    photos: list[dict[str, Any]] = (),
    photo_files: list[dict[str, Any]] = (),
    commands_status: int = 200,
) -> None:
    """A Connect account with one watch, as the gateway answers it."""
    device = {"id": DEVICE_ID, "identificator": DID, "battery": 76, "type": "watch", "settings": {"frequency": 120}}
    if capabilities is not None:
        device["capabilities"] = capabilities
    if last_connection is not None:
        device["lastConnection"] = last_connection
    aioclient_mock.clear_requests()
    if refresh_status == 200:
        aioclient_mock.post(
            f"{API_BASE}/auth/refresh",
            json={"accessToken": "access", "refreshToken": "rotated", "expiresIn": 900},
        )
    else:
        aioclient_mock.post(f"{API_BASE}/auth/refresh", status=refresh_status, text='{"error": {}}')
    aioclient_mock.get(
        f"{API_BASE}/devices/",
        json={"items": [device], "pages": 1},
    )
    aioclient_mock.get(
        f"{API_BASE}/devices/{DEVICE_ID}/positions/latest",
        json={} if position is None else {"item": position},
    )
    if alerts_status == 200:
        aioclient_mock.get(f"{API_BASE}/alerts", json={"items": list(alerts)})
    else:
        aioclient_mock.get(f"{API_BASE}/alerts", status=alerts_status, text='{"error": {}}')
        aioclient_mock.get(f"{API_BASE}/devices/identificator/{DID}/alerts", json={"items": list(alerts)})
    aioclient_mock.get(f"{API_BASE}/devices/{DEVICE_ID}/contact-lists", json={"items": list(contact_lists)})
    if dnd is None:
        aioclient_mock.get(f"{API_BASE}/devices/identificator/{DID}/do-not-disturbs", status=404, text="{}")
    else:
        aioclient_mock.get(f"{API_BASE}/devices/identificator/{DID}/do-not-disturbs", json={"item": dnd})
    aioclient_mock.get(f"{API_BASE}/devices/{DEVICE_ID}/geofences", json={"items": list(geofences)})
    # /photos/files is registered first: a matcher only compares the path.
    aioclient_mock.get(f"{API_BASE}/devices/identificator/{DID}/photos/files", json={"items": list(photo_files)})
    aioclient_mock.get(f"{API_BASE}/devices/identificator/{DID}/photos", json={"items": list(photos)})
    if commands_status == 200:
        aioclient_mock.post(f"{API_BASE}/commands", text="OK")
    else:
        aioclient_mock.post(f"{API_BASE}/commands", status=commands_status, text='{"error": {}}')


def make_connect_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="parent@example.com",
        unique_id="connect:parent@example.com",
        data={CONF_BACKEND: BACKEND_CONNECT, CONF_LOGINNAME: "parent@example.com", CONF_REFRESH_TOKEN: "initial"},
    )


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = make_connect_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _state(hass: HomeAssistant, domain: str, key: str):
    entity_id = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{DID}_{key}")
    return hass.states.get(entity_id) if entity_id else None


async def test_setup_stores_the_rotated_refresh_token(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_gateway(aioclient_mock)
    entry = await _setup(hass)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.data[CONF_REFRESH_TOKEN] == "rotated"
    assert _state(hass, "sensor", "battery").state == "76"
    tracker = _state(hass, "device_tracker", "location")
    assert (tracker.attributes["latitude"], tracker.attributes["longitude"]) == (48.85, 2.35)


@pytest.mark.parametrize("status", [400, 401, 404])
async def test_rejected_refresh_token_asks_to_log_in_again(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int
) -> None:
    mock_gateway(aioclient_mock, refresh_status=status)
    entry = await _setup(hass)

    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert [flow["context"]["source"] for flow in hass.config_entries.flow.async_progress()] == [SOURCE_REAUTH]


@pytest.mark.parametrize("status", [429, 500, 503])
async def test_refresh_failing_on_the_server_side_is_retried(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int
) -> None:
    mock_gateway(aioclient_mock, refresh_status=status)
    entry = await _setup(hass)

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not hass.config_entries.flow.async_progress()


@pytest.mark.parametrize(
    "position",
    [None, {"latitude": 0, "longitude": 0, "steps": 0}, {"steps": 1300}, "unexpected"],
    ids=["no item", "zero", "no coordinates", "not an object"],
)
async def test_position_without_a_fix_keeps_the_last_one(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, position: Any
) -> None:
    mock_gateway(aioclient_mock)
    entry = await _setup(hass)

    mock_gateway(aioclient_mock, position=position)
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()

    tracker = _state(hass, "device_tracker", "location")
    assert (tracker.attributes["latitude"], tracker.attributes["longitude"]) == (48.85, 2.35)
    assert _state(hass, "sensor", "steps").state == "1200"


async def test_non_json_answer_fails_the_poll_and_keeps_the_data(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock)
    entry = await _setup(hass)

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{API_BASE}/devices/", text="<html>Maintenance</html>")
    coordinator = entry.runtime_data.coordinator
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert not coordinator.last_update_success
    assert coordinator.data[DID].battery == 76


async def test_skipped_watch_is_listed_but_not_read(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_gateway(aioclient_mock)
    client = SaveFamilyConnectClient(async_get_clientsession(hass), email="parent@example.com", refresh_token="initial")

    states = await client.async_refresh_watch_states(skip={DID})

    assert states[DID].latitude is None
    assert not [call for call in aioclient_mock.mock_calls if call[1].path.endswith("/positions/latest")]


async def test_rotated_token_is_stored_when_the_caller_is_cancelled(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    answering = asyncio.Event()
    release = asyncio.Event()

    async def slow_refresh(method: str, url: Any, data: Any) -> AiohttpClientMockResponse:
        answering.set()
        await release.wait()
        return AiohttpClientMockResponse(
            method, url, json={"accessToken": "access", "refreshToken": "rotated", "expiresIn": 900}
        )

    aioclient_mock.post(f"{API_BASE}/auth/refresh", side_effect=slow_refresh)
    stored: list[str] = []
    client = SaveFamilyConnectClient(
        async_get_clientsession(hass), email="parent@example.com", refresh_token="initial", on_refresh_token=stored.append
    )

    poll = asyncio.create_task(client.async_refresh_watch_states())
    await answering.wait()
    # Unload or shutdown cancels the poll after the server has received the refresh.
    poll.cancel()
    release.set()
    await client.async_wait_for_token_refresh()

    assert poll.cancelled()
    assert stored == ["rotated"]
    assert client.refresh_token == "rotated"


def _refresh_calls(aioclient_mock: AiohttpClientMocker) -> list:
    return [call for call in aioclient_mock.mock_calls if call[1].path.endswith("/auth/refresh")]


async def test_unloaded_entry_does_not_rotate_the_token(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock)
    entry = await _setup(hass)
    client = entry.runtime_data.client
    assert await hass.config_entries.async_unload(entry.entry_id)

    # A delayed or requested poll that outlives the unload, once its access token has expired.
    aioclient_mock.clear_requests()
    mock_gateway(aioclient_mock)
    client._access_expires_at = 0
    with pytest.raises(SaveFamilyError) as err:
        await client.async_refresh_watch_states()

    assert not isinstance(err.value, SaveFamilyAuthError)
    assert not _refresh_calls(aioclient_mock)
    assert entry.data[CONF_REFRESH_TOKEN] == "rotated"


async def test_refresh_in_progress_finishes_after_close(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    release = asyncio.Event()
    answering = asyncio.Event()

    async def slow_refresh(method: str, url: Any, data: Any) -> AiohttpClientMockResponse:
        answering.set()
        await release.wait()
        return AiohttpClientMockResponse(
            method, url, json={"accessToken": "access", "refreshToken": "rotated", "expiresIn": 900}
        )

    aioclient_mock.post(f"{API_BASE}/auth/refresh", side_effect=slow_refresh)
    stored: list[str] = []
    client = SaveFamilyConnectClient(
        async_get_clientsession(hass), email="parent@example.com", refresh_token="initial", on_refresh_token=stored.append
    )

    poll = asyncio.create_task(client.async_refresh_watch_states())
    await answering.wait()
    client.async_close()
    poll.cancel()
    release.set()
    await client.async_wait_for_token_refresh()

    assert stored == ["rotated"]


def _mock_login(aioclient_mock: AiohttpClientMocker, code_status: int) -> None:
    aioclient_mock.post(
        f"{API_BASE}/auth/login",
        json={"token": "twofa", "availableMethods": [{"methodType": "EMAIL", "isDefault": True}]},
    )
    aioclient_mock.post(f"{API_BASE}/auth/2fa/request-code", text="OK")
    aioclient_mock.post(f"{API_BASE}/auth/twofa/login", status=code_status, text='{"error": {}}')


@pytest.mark.parametrize("status", [400, 401, 403, 404, 410, 422])
async def test_rejected_login_code_is_an_invalid_code(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int
) -> None:
    _mock_login(aioclient_mock, status)
    client = SaveFamilyConnectClient(async_get_clientsession(hass), email="parent@example.com")
    await client.async_start_login("password")

    with pytest.raises(SaveFamilyConnectCodeError):
        await client.async_finish_login("123456")


@pytest.mark.parametrize("status", [408, 429, 500, 503])
async def test_login_code_failing_on_the_server_side_is_not_an_invalid_code(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int
) -> None:
    _mock_login(aioclient_mock, status)
    client = SaveFamilyConnectClient(async_get_clientsession(hass), email="parent@example.com")
    await client.async_start_login("password")

    with pytest.raises(SaveFamilyHTTPError):
        await client.async_finish_login("123456")


@pytest.mark.parametrize("body", [{"items": {}}, {"items": "OK"}, {"total": 1}, "OK"])
async def test_unexpected_device_list_fails_the_poll(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, body: Any
) -> None:
    aioclient_mock.post(
        f"{API_BASE}/auth/refresh", json={"accessToken": "access", "refreshToken": "rotated", "expiresIn": 900}
    )
    aioclient_mock.get(f"{API_BASE}/devices/", json=body)
    client = SaveFamilyConnectClient(async_get_clientsession(hass), email="parent@example.com", refresh_token="initial")

    with pytest.raises(SaveFamilyResponseError, match="no items list"):
        await client.async_refresh_watch_states()


@pytest.mark.parametrize(
    ("minutes_ago", "online"),
    [(2, "on"), (60, "off"), (None, "off")],
    ids=["recent connection", "old connection", "no connection"],
)
async def test_online_follows_the_last_connection(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, minutes_ago: int | None, online: str
) -> None:
    # POSITION is years old: only the watch's last connection can keep it online.
    last_connection = None if minutes_ago is None else int((dt_util.utcnow().timestamp() - minutes_ago * 60) * 1000)
    mock_gateway(aioclient_mock, last_connection=last_connection)
    await _setup(hass)

    assert _state(hass, "binary_sensor", "online").state == online
    assert _state(hass, "binary_sensor", "location_stale").state == "on"


# --- features mapped from the Connect API (alerts, settings, safe zones, photos, commands) ---

CAPABILITIES = {
    "commands": {"enabled": True, "types": ["FIND_DEVICE", "POSITION_REQUEST", "REQUEST_PHOTO", "RESTART"]},
    "doNotDisturbs": {"enabled": True, "maxPeriods": 4},
    "camera": {"enabled": True, "format": "JPEG"},
}


@pytest.mark.parametrize("alerts_status", [200, 400], ids=["account alerts", "device alerts"])
async def test_alerts_fire_events_once_and_not_at_startup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, alerts_status: int
) -> None:
    events = async_capture_events(hass, EVENT_ALARM)
    old = {"id": "a1", "deviceIdentificator": DID, "type": "sos", "createdAt": 1_700_000_000_000}
    other_watch = {"id": "b1", "deviceIdentificator": "999", "type": "sos", "createdAt": 1_700_000_090_000}
    mock_gateway(aioclient_mock, alerts=[old], alerts_status=alerts_status)
    entry = await _setup(hass)

    geofence = {
        "id": "a2",
        "deviceIdentificator": DID,
        "type": "geofenceOut",
        "geofenceAlert": {"isInOrOut": "out", "geofenceId": "g1", "name": "School"},
        "createdAt": 1_700_000_060_000,
    }
    unknown = {"id": "a3", "deviceIdentificator": DID, "type": "somethingNew", "createdAt": 1_700_000_120_000}
    mock_gateway(aioclient_mock, alerts=[unknown, other_watch, geofence, old], alerts_status=alerts_status)
    for _ in range(2):
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

    assert [(event.data["type"], event.data["message"]) for event in events] == [
        ("geofence_exit", "School"),
        ("other", "somethingNew"),
    ]
    assert _state(hass, "event", "alarm").attributes["event_type"] == "other"


async def test_settings_safe_zones_and_dnd(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_gateway(
        aioclient_mock,
        capabilities=CAPABILITIES,
        contact_lists=[
            {"type": "white", "contacts": [{"name": "Grandma", "phone": "+33600000001"}]},
            {"type": "emergency", "contacts": [{"name": "Mum", "phone": "+33600000002"}, {"name": "Dad", "phone": " "}]},
        ],
        dnd={
            "periods": [
                {"start": "8:30", "end": "16:30", "week": "1111100", "enabled": True},
                {"start": "21:00", "end": "07:00", "week": "0000011", "enabled": True},
                {"start": "12:00", "end": "13:00", "week": "1111111", "enabled": False},
            ]
        },
        geofences=[
            {"id": "g1", "name": "Home", "latitude": 48.85, "longitude": 2.35, "radius": 150, "enable": True, "isActive": True},
            {"id": "g2", "name": "Off", "latitude": 48.86, "longitude": 2.36, "radius": 200, "enable": False},
            {"id": "g3", "name": "No position"},
        ],
    )
    await _setup(hass)

    sos = _state(hass, "sensor", "sos_numbers")
    assert sos.state == "1"
    assert sos.attributes["numbers"] == ["+33600000002"]
    zones = _state(hass, "sensor", "safe_zones")
    assert zones.state == "2"
    assert [(zone["name"], zone["radius"], zone["enabled"]) for zone in zones.attributes["zones"]] == [
        ("Home", 150, True),
        ("Off", 200, False),
    ]
    dnd = _state(hass, "sensor", "dnd_schedule")
    assert dnd.attributes["periods"] == [
        {"start": "08:30", "end": "16:30", "weekdays": ["mon", "tue", "wed", "thu", "fri"]},
        {"start": "21:00", "end": "07:00", "weekdays": ["sun", "sat"]},
    ]


async def test_watch_without_dnd_or_camera(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_gateway(aioclient_mock, capabilities={"commands": {"enabled": True, "types": ["FIND_DEVICE"]}})
    await _setup(hass)

    assert _state(hass, "sensor", "dnd_schedule") is None
    assert _state(hass, "image", "latest_photo") is None
    assert _state(hass, "button", "find_watch") is not None
    for key in ("request_location", "take_photo", "restart", "power_off"):
        assert _state(hass, "button", key) is None
    assert not [call for call in aioclient_mock.mock_calls if call[1].path.endswith("/do-not-disturbs")]


async def test_buttons_send_connect_commands(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_gateway(aioclient_mock, capabilities=CAPABILITIES)
    await _setup(hass)
    assert _state(hass, "button", "power_off") is None

    for key in ("find_watch", "request_location", "take_photo", "restart"):
        await hass.services.async_call(
            "button", "press", {"entity_id": _state(hass, "button", key).entity_id}, blocking=True
        )

    assert [call[2] for call in aioclient_mock.mock_calls if call[1].path.endswith("/commands")] == [
        {"device": DID, "command": command, "data": {}}
        for command in ("FIND_DEVICE", "POSITION_REQUEST", "REQUEST_PHOTO", "RESTART")
    ]


async def test_latest_photo(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, hass_client) -> None:
    photo = {"id": "p1", "fileId": "f1", "fileName": "photo.png", "contentType": "image/png", "createdAt": 1_700_000_000_000}
    mock_gateway(
        aioclient_mock,
        capabilities=CAPABILITIES,
        photos=[photo],
        photo_files=[{**photo, "file": {"id": "f1", "file": {"type": "Buffer", "data": list(b"\x89PNG-bytes")}}}],
    )
    await _setup(hass)

    image = _state(hass, "image", "latest_photo")
    assert image.attributes["filename"] == "photo.png"
    client = await hass_client()
    response = await client.get(f"/api/image_proxy/{image.entity_id}")
    assert response.status == 200
    assert response.content_type == "image/png"
    assert await response.read() == b"\x89PNG-bytes"


async def test_forbidden_command_is_an_action_error_not_a_reauth(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock, capabilities=CAPABILITIES, commands_status=403)
    entry = await _setup(hass)

    with pytest.raises(HomeAssistantError, match="refused FIND_DEVICE"):
        await hass.services.async_call(
            "button", "press", {"entity_id": _state(hass, "button", "find_watch").entity_id}, blocking=True
        )
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert not hass.config_entries.flow.async_progress()
