"""The Connect backend against a fake Connect gateway: session, positions and unexpected answers."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from homeassistant.components import persistent_notification
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, EVENT_STATE_CHANGED
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from custom_components.savefamily.connect.client import (
    API_BASE,
    LISTS_REFRESH_INTERVAL,
    SaveFamilyConnectClient,
    SaveFamilyConnectCodeError,
)
from custom_components.savefamily.const import (
    BACKEND_CONNECT,
    CONF_BACKEND,
    CONF_LOGINNAME,
    CONF_REFRESH_TOKEN,
    DATA_SEEN_ALARM_KEYS,
    DOMAIN,
    EVENT_ALARM,
    SEEN_ALARM_KEYS_MAX,
)
from custom_components.savefamily.core.protocol import (
    ALARM_FETCH_COUNT,
    SaveFamilyAuthError,
    SaveFamilyError,
    SaveFamilyHTTPError,
    SaveFamilyResponseError,
)

DID = "860000000000001"
DEVICE_ID = "device-1"
POSITION = {"latitude": 48.85, "longitude": 2.35, "hpe": 20, "steps": 1200, "positionDate": 1_700_000_000_000}


def alert(alert_type: str, created_ms: int) -> dict[str, Any]:
    return {"type": alert_type, "createdAt": created_ms, "reportedAt": created_ms}


def mock_gateway(
    aioclient_mock: AiohttpClientMocker,
    *,
    position: Any = POSITION,
    refresh_status: int = 200,
    alerts: Any = None,
    commands: list[str] | None = None,
    contact_lists: Any = None,
    geofences_status: int = 200,
    commands_status: int = 200,
    disconnected: bool | None = None,
    last_connection: int | None = None,
) -> None:
    """A Connect account with one watch, as the gateway answers it."""
    device = {
        "id": DEVICE_ID,
        "identificator": DID,
        "battery": 76,
        "type": "watch",
        "capabilities": {"commands": {"enabled": True, "types": commands or []}},
    }
    if last_connection is not None:
        device["lastConnection"] = last_connection
    if disconnected is not None:
        device["flags"] = {"isDisconnect": disconnected}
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
    if isinstance(alerts, str):
        aioclient_mock.get(f"{API_BASE}/devices/{DEVICE_ID}/alerts", text=alerts)
    else:
        answer = alerts if isinstance(alerts, dict) else {"items": alerts or []}
        aioclient_mock.get(f"{API_BASE}/devices/{DEVICE_ID}/alerts", json=answer)
    if contact_lists is None:
        contact_lists = {"items": [{"type": "emergency", "contacts": [{}, {}]}]}
    aioclient_mock.get(f"{API_BASE}/devices/{DEVICE_ID}/contact-lists", json=contact_lists)
    if geofences_status == 200:
        aioclient_mock.get(f"{API_BASE}/devices/{DEVICE_ID}/geofences", json={"items": [{}], "total": 1})
    else:
        aioclient_mock.get(f"{API_BASE}/devices/{DEVICE_ID}/geofences", status=geofences_status, text="{}")
    aioclient_mock.post(f"{API_BASE}/commands", status=commands_status, text="OK")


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


async def test_unload_after_shutdown_logs_no_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, caplog: pytest.LogCaptureFixture
) -> None:
    mock_gateway(aioclient_mock)
    entry = await _setup(hass)

    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)

    assert "Unable to remove unknown job listener" not in caplog.text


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


async def _poll(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()


async def test_alerts_created_in_the_same_millisecond_all_fire(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock, alerts=[alert("lowBattery", 1_000)])
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_ALARM)

    # The zone exit is seen first; the SOS of the same millisecond is listed only at the next poll.
    mock_gateway(aioclient_mock, alerts=[alert("geofenceOut", 2_000), alert("lowBattery", 1_000)])
    await _poll(hass, entry)
    mock_gateway(
        aioclient_mock, alerts=[alert("sos", 2_000), alert("geofenceOut", 2_000), alert("lowBattery", 1_000)]
    )
    await _poll(hass, entry)

    assert [event.data["type"] for event in events] == ["geofence_exit", "sos"]
    assert _state(hass, "event", "alarm").attributes["event_type"] == "sos"


def _alarm_entity_events(hass: HomeAssistant) -> list[str]:
    """Event types the alarm event entity fires, one per state write."""
    entity_id = er.async_get(hass).async_get_entity_id("event", DOMAIN, f"{DID}_alarm")
    fired: list[str] = []

    @callback
    def _changed(event) -> None:
        if event.data["entity_id"] == entity_id and (new := event.data["new_state"]):
            fired.append(new.attributes["event_type"])

    hass.bus.async_listen(EVENT_STATE_CHANGED, _changed)
    return fired


async def test_alert_of_the_same_millisecond_listed_late_fires(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock)
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_ALARM)
    entity_events = _alarm_entity_events(hass)

    # A low battery created in the same millisecond as a zone exit, listed one poll later.
    mock_gateway(aioclient_mock, alerts=[alert("geofenceOut", 2_000)])
    await _poll(hass, entry)
    mock_gateway(aioclient_mock, alerts=[alert("lowBattery", 2_000), alert("geofenceOut", 2_000)])
    await _poll(hass, entry)
    # Listed again: already reported.
    await _poll(hass, entry)

    assert [event.data["type"] for event in events] == ["geofence_exit", "low_battery"]
    assert entity_events == ["geofence_exit", "low_battery"]


async def test_failed_poll_does_not_replay_alerts_on_the_entity(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock)
    entry = await _setup(hass)
    entity_events = _alarm_entity_events(hass)

    mock_gateway(aioclient_mock, alerts=[alert("sos", 2_000)])
    await _poll(hass, entry)
    # A failed poll notifies the listeners again with the previous data.
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{API_BASE}/devices/", text="<html>Maintenance</html>")
    await _poll(hass, entry)

    assert entity_events == ["sos"]


async def test_old_alert_back_in_the_window_does_not_fire(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    # A full window at startup: older alerts may exist beyond it.
    window = [alert("geofenceIn", 1_000 + i) for i in range(ALARM_FETCH_COUNT, 0, -1)]
    mock_gateway(aioclient_mock, alerts=window)
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_ALARM)

    # The newest alert is deleted on the server: an older SOS slides into the window.
    mock_gateway(aioclient_mock, alerts=[*window[1:], alert("sos", 900)])
    await _poll(hass, entry)

    assert events == []


async def test_seen_alerts_stay_bounded(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_gateway(aioclient_mock)
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_ALARM)

    created: list[dict[str, Any]] = []
    for poll in range(30):
        created = [alert("lowBattery", 10_000 + poll * 10 + i) for i in range(10, 0, -1)] + created
        mock_gateway(aioclient_mock, alerts=created[:ALARM_FETCH_COUNT])
        await _poll(hass, entry)

    seen = hass.data[DATA_SEEN_ALARM_KEYS][DID]
    assert len(events) == 300
    assert len(seen._ids) == SEEN_ALARM_KEYS_MAX
    # Forgotten long ago, listed again: still not new.
    mock_gateway(aioclient_mock, alerts=[*created[:ALARM_FETCH_COUNT - 1], created[-1]])
    await _poll(hass, entry)
    assert len(events) == 300


@pytest.mark.parametrize("answer", ["<html>Maintenance</html>", {"error": "busy"}], ids=["not JSON", "no items"])
async def test_unexpected_alerts_answer_does_not_replay_old_alerts(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, answer: Any
) -> None:
    old = [alert("sos", 1_000), alert("geofenceOut", 2_000)]
    # The first poll after a restart gets a maintenance page or an envelope without items.
    mock_gateway(aioclient_mock, alerts=answer)
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_ALARM)

    mock_gateway(aioclient_mock, alerts=old)
    await _poll(hass, entry)
    mock_gateway(aioclient_mock, alerts=[*old, alert("lowBattery", 3_000)])
    await _poll(hass, entry)

    assert [event.data["type"] for event in events] == ["low_battery"]


async def test_unexpected_contacts_answer_keeps_the_counts(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock)
    entry = await _setup(hass)
    client = entry.runtime_data.client
    # The counts are due to be read again.
    client._lists = {did: (read_at - LISTS_REFRESH_INTERVAL, *counts) for did, (read_at, *counts) in client._lists.items()}

    mock_gateway(aioclient_mock, contact_lists={"error": "busy"})
    await _poll(hass, entry)

    assert entry.runtime_data.coordinator.data[DID].sos_contacts == 2
    assert entry.runtime_data.coordinator.data[DID].safe_zones == 1


async def test_buttons_follow_the_commands_the_watch_accepts(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock, commands=[])
    entry = await _setup(hass)

    assert _state(hass, "button", "request_location").state == "unavailable"
    assert _state(hass, "button", "take_photo") is None

    mock_gateway(aioclient_mock, commands=["POSITION_REQUEST"])
    await _poll(hass, entry)

    assert _state(hass, "button", "request_location").state != "unavailable"
    assert _state(hass, "button", "find_watch").state == "unavailable"


async def test_alert_with_a_decimal_creation_time_fires(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock)
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_ALARM)

    mock_gateway(aioclient_mock, alerts=[{"type": "sos", "createdAt": 2000.0, "reportedAt": 2000.0}])
    await _poll(hass, entry)

    assert [(event.data["type"], event.data["alarm_id"]) for event in events] == [("sos", 2000)]


async def test_alert_older_than_those_listed_at_startup_does_not_fire(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    # Fewer alerts than a full window: the server may still hold older ones, e.g. unparseable ones.
    listed = [alert("geofenceIn", 3_000), alert("geofenceOut", 2_000), alert("lowBattery", 1_000)]
    mock_gateway(aioclient_mock, alerts=listed)
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_ALARM)

    mock_gateway(aioclient_mock, alerts=[*listed, alert("sos", 500)])
    await _poll(hass, entry)

    assert events == []


async def test_identical_alerts_of_the_same_millisecond_all_fire(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock)
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_ALARM)

    # Leaving two safe zones at once: same type, same millisecond, the second listed a poll later.
    mock_gateway(aioclient_mock, alerts=[alert("geofenceOut", 2_000)])
    await _poll(hass, entry)
    mock_gateway(aioclient_mock, alerts=[alert("geofenceOut", 2_000), alert("geofenceOut", 2_000)])
    await _poll(hass, entry)
    await _poll(hass, entry)

    assert [event.data["type"] for event in events] == ["geofence_exit", "geofence_exit"]


async def test_failing_safe_zones_keep_the_contacts_count_and_wait(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock, geofences_status=500)
    entry = await _setup(hass)

    data = entry.runtime_data.coordinator.data[DID]
    assert (data.sos_contacts, data.safe_zones) == (2, None)
    # Tried again after LISTS_REFRESH_INTERVAL, not at every poll.
    mock_gateway(aioclient_mock, geofences_status=500)
    await _poll(hass, entry)
    assert not [call for call in aioclient_mock.mock_calls if "/contact-lists" in str(call[1]) or "/geofences" in str(call[1])]


async def test_command_refused_for_the_watch_does_not_ask_to_log_in(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock, commands=["FIND_DEVICE"])
    await _setup(hass)
    mock_gateway(aioclient_mock, commands=["FIND_DEVICE"], commands_status=403)

    entity_id = _state(hass, "button", "find_watch").entity_id
    # A failed command, not ConfigEntryAuthFailed.
    with pytest.raises(UpdateFailed):
        await hass.services.async_call("button", "press", {"entity_id": entity_id}, blocking=True)

    # The device list proved the session: no token rotation for one watch's rights.
    assert _refresh_calls(aioclient_mock) == []


async def test_offline_notification_goes_once_the_watch_is_back(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_gateway(aioclient_mock, commands=["FIND_DEVICE"], disconnected=True)
    entry = await _setup(hass)
    notifications = persistent_notification._async_get_or_create_notifications(hass)

    entity_id = _state(hass, "button", "find_watch").entity_id
    await hass.services.async_call("button", "press", {"entity_id": entity_id}, blocking=True)
    assert f"{DOMAIN}_{DID}_offline" in notifications
    assert not [call for call in aioclient_mock.mock_calls if call[1].path.endswith("/commands")]

    mock_gateway(aioclient_mock, commands=["FIND_DEVICE"], disconnected=False)
    await _poll(hass, entry)

    assert f"{DOMAIN}_{DID}_offline" not in notifications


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


def mock_login(aioclient_mock: AiohttpClientMocker, *, login_status: int = 200, code_status: int = 200) -> None:
    """The password step, the emailed code request and the code step of a Connect login."""
    if login_status == 200:
        aioclient_mock.post(
            f"{API_BASE}/auth/login",
            json={"token": "twofa", "availableMethods": [{"methodType": "EMAIL", "isDefault": True}]},
        )
    else:
        aioclient_mock.post(f"{API_BASE}/auth/login", status=login_status, text='{"error": {}}')
    aioclient_mock.post(f"{API_BASE}/auth/2fa/request-code", text="OK")
    if code_status == 200:
        aioclient_mock.post(
            f"{API_BASE}/auth/twofa/login",
            json={"accessToken": "access", "refreshToken": "from-login", "expiresIn": 900},
        )
    else:
        aioclient_mock.post(f"{API_BASE}/auth/twofa/login", status=code_status, text='{"error": {}}')


@pytest.mark.parametrize("status", [400, 401, 403, 404, 410, 422])
async def test_rejected_login_code_is_an_invalid_code(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int
) -> None:
    mock_login(aioclient_mock, code_status=status)
    client = SaveFamilyConnectClient(async_get_clientsession(hass), email="parent@example.com")
    await client.async_start_login("password")

    with pytest.raises(SaveFamilyConnectCodeError):
        await client.async_finish_login("123456")


@pytest.mark.parametrize("status", [408, 429, 500, 503])
async def test_login_code_failing_on_the_server_side_is_not_an_invalid_code(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int
) -> None:
    mock_login(aioclient_mock, code_status=status)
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
