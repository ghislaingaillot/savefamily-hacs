"""Async client for the SaveFamily Connect REST gateway.

Connect is a separate platform from Classic (tgelec/myaqsh): plain JSON over HTTPS,
a JWT access token (15 minutes, sent as a cookie) and a refresh token that the server rotates
on every refresh, each time with a fresh 30-day window. Login needs an emailed code
once; after that the stored refresh token keeps the session alive while Home
Assistant keeps polling. See docs/CONNECT.md.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import logging
import time
from collections import Counter
from collections.abc import Callable, Container
from dataclasses import replace
from datetime import UTC, datetime
from json import dumps as json_dumps
from json import loads as json_loads
from typing import Any
from urllib.parse import quote, urlencode

import aiohttp

from ..core.protocol import (
    ALARM_TYPE_OTHER,
    COMMAND_CALL_BACK,
    CONNECT_ALERT_TYPES,
    CONNECT_COMMANDS,
    CONNECT_FEATURE_DND,
    DEVICE_OFFLINE_MESSAGE,
    DEVICE_OFFLINE_STATUS,
    DndPeriod,
    PhotoWallItem,
    SafeZone,
    SaveFamilyAlarm,
    SaveFamilyAuthError,
    SaveFamilyConnectionError,
    SaveFamilyError,
    SaveFamilyHTTPError,
    SaveFamilyResponseError,
    SaveFamilySettings,
    SaveFamilyWatch,
    SaveFamilyWatchState,
    coerce_accuracy,
    coerce_float,
    coerce_int,
)

_LOGGER = logging.getLogger(__name__)

API_BASE = "https://api-platform.pro.savefamily.app/gateway/api"
PORTAL_ORIGIN = "https://portal.savefamily.app"
ACCESS_COOKIE = "token"
DEFAULT_2FA_METHOD = "EMAIL"
LOGIN_PLATFORM = "web"
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
# Refresh the access token a little before the server expires it.
TOKEN_EXPIRY_MARGIN = 60
# Access-token lifetime when a token response omits `expiresIn` (the server sends 900).
DEFAULT_ACCESS_LIFETIME = 900.0
# Refresh rejections that are not about the token: a timeout and rate limiting.
_TRANSIENT_CLIENT_ERRORS = (408, 429)
# Safety cap on `/devices/` pages; a family account has one.
MAX_DEVICE_PAGES = 20
# Position fields that identify nearby Wi-Fi networks; never kept in entity state.
_PRIVATE_POSITION_KEYS = ("networks", "message", "address")
# Alerts read per poll; the portal pages its alert list by 10.
ALERT_PAGE_SIZE = 10
# The contact list whose numbers the watch calls on SOS.
CONTACT_LIST_EMERGENCY = "emergency"


class SaveFamilyConnectCodeError(SaveFamilyAuthError):
    """The emailed login code was rejected."""


class SaveFamilyConnectForbiddenError(SaveFamilyAuthError):
    """HTTP 403: the session may not do this (an auth error for the session-wide calls)."""


class SaveFamilyConnectClient:
    """Connect client exposing the same surface the coordinator uses for Classic."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        *,
        email: str,
        refresh_token: str | None = None,
        on_refresh_token: Callable[[str], None] | None = None,
    ) -> None:
        self._session = session
        self.email = email
        self._refresh_token = refresh_token
        self._on_refresh_token = on_refresh_token
        self._access_token: str | None = None
        self._access_expires_at = 0.0
        self._twofa_token: str | None = None
        self._twofa_method = DEFAULT_2FA_METHOD
        self._lock = asyncio.Lock()
        self._refresh_task: asyncio.Task[None] | None = None
        self._closed = False
        # did -> device of the last device list: its UUID, settings and capabilities.
        self._devices: dict[str, dict[str, Any]] = {}
        # Index in _alert_requests() of the alerts request the gateway accepts.
        self._alerts_form = 0

    @property
    def refresh_token(self) -> str | None:
        return self._refresh_token

    @property
    def login_method(self) -> str:
        """Where the login code was sent (e.g. EMAIL), once the password step ran."""
        return self._twofa_method

    # --- login (config flow) -------------------------------------------------

    async def async_start_login(self, password: str) -> str:
        """Check email/password and have the server send a login code; return its method."""
        data = await self._request(
            "POST", "/auth/login", json={"email": self.email, "password": password}, auth=False
        )
        token = data.get("token")
        if not isinstance(token, str) or not token:
            raise SaveFamilyError("login response has no 2FA session")
        methods = [m for m in data.get("availableMethods") or [] if isinstance(m, dict)]
        default = next((m for m in methods if m.get("isDefault")), methods[0] if methods else {})
        self._twofa_token = token
        self._twofa_method = default.get("methodType") or DEFAULT_2FA_METHOD
        await self._request(
            "POST",
            "/auth/2fa/request-code",
            json={"token": token, "methodType": self._twofa_method},
            auth=False,
            bare_ok=True,
        )
        return self._twofa_method

    async def async_finish_login(self, code: str) -> None:
        """Exchange the emailed code for tokens."""
        if self._twofa_token is None:
            raise SaveFamilyError("login code requested before the password step")
        try:
            data = await self._request(
                "POST",
                "/auth/twofa/login",
                json={
                    "token": self._twofa_token,
                    "code": code.strip(),
                    "methodType": self._twofa_method,
                    "platform": LOGIN_PLATFORM,
                    "rememberMe": True,
                },
                auth=False,
            )
        except SaveFamilyAuthError as exc:
            raise SaveFamilyConnectCodeError(str(exc)) from exc
        except SaveFamilyHTTPError as exc:
            # A wrong or expired code may come back as another client error (400, 404, 422...).
            if _is_rejection(exc.status):
                raise SaveFamilyConnectCodeError(str(exc)) from exc
            raise
        self._store_tokens(data)

    # --- session ---------------------------------------------------------------

    async def _async_ensure_access_token(self) -> None:
        async with self._lock:
            if self._access_token and time.monotonic() < self._access_expires_at:
                return
            await self._async_refresh_access_token()

    async def _async_refresh_access_token(self) -> None:
        if not self._refresh_token:
            raise SaveFamilyAuthError("no Connect session; log in again")
        # The refresh and the storage of the rotated token run in one task that cancelling the caller
        # (unload, shutdown) does not interrupt: a token the server has rotated must reach the entry.
        if self._refresh_task is None:
            if self._closed:
                # Unloaded: a poll still running must not rotate the token the reloaded entry has read.
                raise SaveFamilyError("SaveFamily Connect client is closed")
            self._refresh_task = asyncio.ensure_future(self._async_do_refresh())
            self._refresh_task.add_done_callback(self._refresh_done)
        await asyncio.shield(self._refresh_task)

    async def _async_do_refresh(self) -> None:
        try:
            data = await self._request(
                "POST", "/auth/refresh", json={"refreshToken": self._refresh_token}, auth=False
            )
        except SaveFamilyHTTPError as exc:
            # The server answers a rejected refresh token with 401; any other client error means
            # the same, while a timeout, rate limiting or a server error is retried at the next poll.
            if _is_rejection(exc.status):
                raise SaveFamilyAuthError(f"refresh token rejected: {exc}") from exc
            raise
        self._store_tokens(data)

    def _refresh_done(self, task: asyncio.Task[None]) -> None:
        self._refresh_task = None
        if not task.cancelled():
            # Retrieved here too, for when the caller that started it was cancelled.
            task.exception()

    def async_close(self) -> None:
        """Start no further token refresh (unload); one in progress still finishes."""
        self._closed = True

    async def async_wait_for_token_refresh(self) -> None:
        """Let a refresh in progress finish and store its token (unload, shutdown)."""
        if (task := self._refresh_task) is not None:
            await asyncio.wait([task])

    def _store_tokens(self, data: dict[str, Any]) -> None:
        access = data.get("accessToken")
        refresh = data.get("refreshToken")
        if not isinstance(access, str) or not isinstance(refresh, str):
            raise SaveFamilyError("token response is missing accessToken or refreshToken")
        lifetime = coerce_float(data.get("expiresIn"))
        if lifetime is None or lifetime <= 0:
            lifetime = DEFAULT_ACCESS_LIFETIME
        self._access_token = access
        self._access_expires_at = time.monotonic() + max(lifetime - TOKEN_EXPIRY_MARGIN, 0)
        if refresh != self._refresh_token:
            self._refresh_token = refresh
            if self._on_refresh_token is not None:
                self._on_refresh_token(refresh)

    # --- data ------------------------------------------------------------------

    async def async_refresh_watch_states(
        self,
        previous: dict[str, SaveFamilyWatchState] | None = None,
        skip: Container[str] = (),
    ) -> dict[str, SaveFamilyWatchState]:
        """State of every watch of the account; those in skip are listed but not read."""
        previous = previous or {}
        states: dict[str, SaveFamilyWatchState] = {}
        for device in await self._async_list_devices():
            if not isinstance(device, dict) or not device.get("id"):
                continue
            watch = _watch_from_device(device)
            self._devices[watch.did] = device
            if watch.did in skip:
                states[watch.did] = SaveFamilyWatchState(watch=watch)
                continue
            try:
                # The device list already proved the session, so a 401/403 here is about
                # this watch only (e.g. limited sharing) and must not end the session.
                latest = await self._authed(
                    "GET", f"/devices/{watch.did_id}/positions/latest", retry_auth=False
                )
            except SaveFamilyError as exc:
                _LOGGER.debug("Latest position of %s failed: %s", watch.did, exc)
                latest = {}
            states[watch.did] = _state_from_position(watch, device, latest.get("item"), previous.get(watch.did))
        if not states:
            # Like Classic: an empty list keeps the last data instead of removing every device.
            raise SaveFamilyResponseError(None, "no watches were found on this SaveFamily Connect account", {})
        return states

    async def _async_list_devices(self) -> list[Any]:
        """All pages of `GET /devices/` (`{total, items, page, pages}`)."""
        items: list[Any] = []
        page = 1
        while True:
            data = await self._authed("GET", "/devices/" if page == 1 else f"/devices/?page={page}")
            page_items = data.get("items")
            if not isinstance(page_items, list):
                raise SaveFamilyResponseError(None, "GET /devices/: unexpected response, no items list", {})
            items.extend(page_items)
            pages = coerce_int(data.get("pages")) or 1
            if page >= min(pages, MAX_DEVICE_PAGES) or not page_items:
                return items
            page += 1

    def _device(self, did: str) -> dict[str, Any]:
        """The watch as the last device list described it."""
        if (device := self._devices.get(did)) is None:
            raise SaveFamilyError(f"watch {did} is not on this SaveFamily Connect account")
        return device

    async def async_find_alarms(self, did: str) -> list[SaveFamilyAlarm]:
        """Latest alerts of the watch, oldest first.

        Connect alert ids are UUIDs. The creation time (epoch ms) orders the alerts, and with the
        type and the rank among identical alerts makes the key the coordinator dedupes on.
        """
        data = await self._async_get_alerts(did)
        alarms: list[SaveFamilyAlarm] = []
        for item in _items(data):
            if str(item.get("deviceIdentificator") or did) != did:
                continue
            created = coerce_int(item.get("createdAt"))
            if created is None or created <= 0:
                continue
            alert_type = str(item.get("type") or "")
            geofence = item.get("geofenceAlert")
            message = str(geofence.get("name") or "") if isinstance(geofence, dict) else ""
            alarms.append(
                SaveFamilyAlarm(
                    id=created,
                    type=CONNECT_ALERT_TYPES.get(alert_type, ALARM_TYPE_OTHER),
                    type_code=None,
                    message=message or alert_type,
                    created=_timestamp(created),
                    key=(created, alert_type),
                )
            )
        alarms.sort(key=lambda alarm: alarm.id)
        # Identical alerts of the same millisecond (two safe zones left at once) differ only by rank.
        occurrences: Counter[Any] = Counter()
        ranked = []
        for alarm in alarms:
            ranked.append(replace(alarm, key=(*alarm.key, occurrences[alarm.key])))
            occurrences[alarm.key] += 1
        return ranked

    async def _async_get_alerts(self, did: str) -> dict[str, Any]:
        """Latest alerts, through the first request form the gateway accepts.

        The portal reads the account's alerts with GET /alerts (page, pageSize 10, createdAt DESC);
        GET /devices/identificator/{id}/alerts answers 400 to the criteria other lists accept.
        A form answering 400 is not tried again.
        """
        forms = _alert_requests(did)
        for index in range(self._alerts_form, len(forms)):
            try:
                data = await self._authed("GET", forms[index])
            except SaveFamilyHTTPError as exc:
                if exc.status != 400 or index == len(forms) - 1:
                    raise
                _LOGGER.debug("Alerts request %s refused, trying the next form: %s", forms[index], exc)
                continue
            if index != self._alerts_form:
                _LOGGER.debug("Reading alerts with %s", forms[index])
                self._alerts_form = index
            return data
        raise SaveFamilyError("no alerts request accepted")

    async def async_send_command(
        self, did: str, command: str, *params: str, with_model: bool = False
    ) -> None:
        """Send the Connect command matching a Classic command code (POST /commands)."""
        watch = _watch_from_device(self._device(did))
        candidates = CONNECT_COMMANDS.get(command, ())
        name = next(
            (name for name in candidates if watch.commands is None or name in watch.commands), None
        )
        if name is None:
            raise SaveFamilyError(
                f"{watch.name} does not support this command on SaveFamily Connect"
                if candidates
                else "This command is not supported on SaveFamily Connect yet"
            )
        data: dict[str, Any] = {}
        if command == COMMAND_CALL_BACK:
            if not params:
                raise SaveFamilyError("call back needs a phone number")
            data["phone_number"] = params[0]
        try:
            await self._authed(
                "POST", "/commands", json={"device": did, "command": name, "data": data}, bare_ok=True
            )
        except SaveFamilyConnectForbiddenError as exc:
            # The session is fine (the device list just worked). Seen on a real watch: the gateway
            # answers 403 while the watch is switched off, and 200 once it is back on.
            if _disconnected(self._device(did)):
                # The server says so too: the coordinator notifies, and clears it once reconnected.
                raise SaveFamilyResponseError(DEVICE_OFFLINE_STATUS, DEVICE_OFFLINE_MESSAGE, {}) from exc
            raise SaveFamilyError(
                f"SaveFamily Connect refused {name} for {watch.name} (HTTP 403): the watch is "
                "probably switched off or out of network. Try again once it is back online."
            ) from exc

    async def async_find_settings(self, did: str) -> SaveFamilySettings:
        """Location interval, emergency (SOS) contacts and Do Not Disturb periods."""
        device = self._device(did)
        settings = device.get("settings") if isinstance(device.get("settings"), dict) else {}
        lists = await self._authed(
            "GET", f"/devices/{quote(str(device['id']))}/contact-lists" + _criteria(page_size=50)
        )
        sos_numbers = tuple(
            str(contact.get("phone") or "").strip()
            for contact_list in _items(lists)
            if contact_list.get("type") == CONTACT_LIST_EMERGENCY
            for contact in contact_list.get("contacts") or []
            if isinstance(contact, dict) and str(contact.get("phone") or "").strip()
        )
        dnd_periods = None
        if CONNECT_FEATURE_DND in _features(device):
            dnd_periods = await self._async_find_dnd_periods(did)
        return SaveFamilySettings(
            setting_id=str(device["id"]),
            upinterval=coerce_int(settings.get("frequency")),
            sos_numbers=sos_numbers,
            center_number="",
            dnd_periods=dnd_periods,
        )

    async def _async_find_dnd_periods(self, did: str) -> list[DndPeriod] | None:
        try:
            data = await self._authed("GET", f"/devices/identificator/{quote(did)}/do-not-disturbs")
        except SaveFamilyHTTPError as exc:
            if exc.status == 404:
                # Never configured.
                return []
            raise
        item = data.get("item")
        if not isinstance(item, dict):
            return []
        periods = []
        for period in item.get("periods") or []:
            if not isinstance(period, dict) or period.get("enabled") is False:
                continue
            try:
                periods.append(
                    DndPeriod.from_connect(
                        _hh_mm(period.get("start")),
                        _hh_mm(period.get("end")),
                        str(period.get("week") or ""),
                    )
                )
            except ValueError as exc:
                # A schedule read only in part would look complete: report it as unknown.
                _LOGGER.debug("Unreadable Do Not Disturb period of %s: %s (%s)", did, period, exc)
                return None
        return periods

    async def async_find_safe_zones(self, did: str) -> list[SafeZone]:
        device = self._device(did)
        data = await self._authed(
            "GET", f"/devices/{quote(str(device['id']))}/geofences" + _criteria(page_size=50)
        )
        zones = []
        for item in _items(data):
            latitude = coerce_float(item.get("latitude"))
            longitude = coerce_float(item.get("longitude"))
            if latitude is None or longitude is None:
                continue
            zones.append(
                SafeZone(
                    id=str(item.get("id") or ""),
                    number=None,
                    name=str(item.get("name") or ""),
                    latitude=latitude,
                    longitude=longitude,
                    radius=coerce_int(item.get("radius")),
                    enabled=item.get("enable") is not False and item.get("isActive") is not False,
                )
            )
        return zones

    async def async_find_latest_photo(self, did: str) -> PhotoWallItem | None:
        data = await self._authed(
            "GET",
            f"/devices/identificator/{quote(did)}/photos" + _criteria(page_size=1, order_by="createdAt"),
        )
        for item in _items(data):
            if not item.get("id"):
                continue
            return PhotoWallItem(
                id=str(item["id"]),
                filename=str(item.get("fileName") or item.get("fileId") or ""),
                created=_timestamp(item.get("createdAt")),
                content_type=str(item.get("contentType") or "") or None,
            )
        return None

    async def async_download_photo(self, did: str, filename: str) -> bytes:
        """The latest photo of the watch, with its file (`/photos/files` embeds it)."""
        data = await self._authed(
            "GET",
            f"/devices/identificator/{quote(did)}/photos/files"
            + _criteria(page_size=1, order_by="createdAt"),
        )
        for item in _items(data):
            file = item.get("file")
            if isinstance(file, dict) and (content := _file_bytes(file.get("file"))) is not None:
                return content
        raise SaveFamilyError(f"no photo file for {did}")

    async def _authed(
        self, method: str, path: str, *, retry_auth: bool = True, **kwargs: Any
    ) -> dict[str, Any]:
        await self._async_ensure_access_token()
        try:
            return await self._request(method, path, **kwargs)
        except SaveFamilyAuthError:
            if not retry_auth:
                raise
            # Access token revoked early: one refresh and retry.
            async with self._lock:
                await self._async_refresh_access_token()
            return await self._request(method, path, **kwargs)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        auth: bool = True,
        bare_ok: bool = False,
    ) -> dict[str, Any]:
        """JSON body of a 2xx answer; bare_ok accepts a non-JSON one (an action answering "OK")."""
        request_headers = {
            "Accept": "application/json",
            "Origin": PORTAL_ORIGIN,
            "Referer": f"{PORTAL_ORIGIN}/",
            **(headers or {}),
        }
        if auth and self._access_token:
            # The gateway reads the access token from the portal's `token` cookie.
            request_headers["Authorization"] = f"Bearer {self._access_token}"
            request_headers["Cookie"] = f"{ACCESS_COOKIE}={self._access_token}"
        try:
            async with self._session.request(
                method,
                f"{API_BASE}{path}",
                json=json,
                headers=request_headers,
                timeout=REQUEST_TIMEOUT,
            ) as response:
                text = await response.text(errors="replace")
                status = response.status
        except (aiohttp.ClientError, TimeoutError) as exc:
            raise SaveFamilyConnectionError(f"{method} {path}: {exc}") from exc

        _LOGGER.debug("Connect %s %s -> %s", method, path, status)
        if status == 403:
            raise SaveFamilyConnectForbiddenError(f"{method} {path}: HTTP 403 {_error_message(text)}")
        if status == 401:
            raise SaveFamilyAuthError(f"{method} {path}: HTTP 401 {_error_message(text)}")
        if status >= 400:
            raise SaveFamilyHTTPError(status, f"{method} {path}: {_error_message(text)}")
        try:
            payload = json_loads(text)
        except ValueError:
            if bare_ok:
                return {}
            # A maintenance page or an empty body: not an answer to read data from.
            raise SaveFamilyResponseError(None, f"{method} {path}: not JSON: {_error_message(text)}", {}) from None
        return payload if isinstance(payload, dict) else {"items": payload}


def _error_message(text: str) -> str:
    return text[:200]


def _criteria(
    *,
    page_size: int,
    order_by: str | None = None,
    direction: str = "desc",
    page: int | None = None,
    filters: list[dict[str, Any]] | None = None,
) -> str:
    """Query string of a list request, as the portal builds it (orderBy and filters are base64 JSON)."""
    params: dict[str, str] = {}
    if page is not None:
        params["page"] = str(page)
    params["pageSize"] = str(page_size)
    if order_by is not None:
        params["orderBy"] = _b64_json([{"field": order_by, "sortDirection": direction}])
    if filters:
        params["filters"] = _b64_json(filters)
    return f"?{urlencode(params)}"


def _b64_json(value: Any) -> str:
    return base64.b64encode(json_dumps(value, separators=(",", ":")).encode()).decode()


def _alert_requests(did: str) -> list[str]:
    """Alert list requests, most likely accepted first (the portal's own request comes first)."""
    device_path = f"/devices/identificator/{quote(did)}/alerts"
    by_device = [{"field": "deviceIdentificator", "operator": "equal", "value": did}]
    newest_first = {"page": 1, "page_size": ALERT_PAGE_SIZE, "order_by": "createdAt", "direction": "DESC"}
    return [
        "/alerts" + _criteria(**newest_first, filters=by_device),
        "/alerts" + _criteria(**newest_first),
        device_path + _criteria(**newest_first),
        device_path + _criteria(page=1, page_size=ALERT_PAGE_SIZE),
    ]


def _hh_mm(value: Any) -> str:
    """Connect times may drop the leading zero ("8:15") or add seconds ("08:15:00")."""
    parts = str(value or "").strip().split(":")
    if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
        return str(value or "")
    return f"{int(parts[0]):02d}:{int(parts[1]):02d}"


def _items(data: dict[str, Any]) -> list[dict[str, Any]]:
    items = data.get("items")
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def _features(device: dict[str, Any]) -> frozenset[str]:
    """Enabled `capabilities` of a device (those given as `{enabled: true, ...}`)."""
    capabilities = device.get("capabilities")
    if not isinstance(capabilities, dict):
        return frozenset()
    return frozenset(
        key for key, value in capabilities.items() if isinstance(value, dict) and value.get("enabled") is True
    )


def _commands(device: dict[str, Any]) -> frozenset[str] | None:
    """Commands the device accepts; None when the device list does not say."""
    capabilities = device.get("capabilities")
    commands = capabilities.get("commands") if isinstance(capabilities, dict) else None
    if not isinstance(commands, dict):
        return None
    if commands.get("enabled") is False:
        return frozenset()
    types = commands.get("types")
    return frozenset(str(name) for name in types) if isinstance(types, list) else None


def _file_bytes(value: Any) -> bytes | None:
    """An embedded file: a serialized Node Buffer (`{type: Buffer, data: [...]}`) or base64."""
    if isinstance(value, dict) and value.get("type") == "Buffer" and isinstance(value.get("data"), list):
        try:
            return bytes(value["data"])
        except (TypeError, ValueError):
            return None
    if isinstance(value, str) and value:
        if value.startswith("data:") and "," in value:
            value = value.split(",", 1)[1]
        try:
            return base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError):
            return None
    return None


def _is_rejection(status: int) -> bool:
    """A client error about the request itself, not a timeout or rate limiting."""
    return 400 <= status < 500 and status not in _TRANSIENT_CLIENT_ERRORS


def _timestamp(value: Any) -> datetime | None:
    """Connect timestamps are epoch milliseconds; anything unparseable is None."""
    millis = coerce_float(value)
    if millis is None or millis <= 0:
        return None
    try:
        return datetime.fromtimestamp(millis / 1000, UTC)
    except (OverflowError, OSError, ValueError):
        return None


def _watch_from_device(device: dict[str, Any]) -> SaveFamilyWatch:
    return SaveFamilyWatch(
        did=str(device.get("identificator") or device["id"]),
        did_id=str(device["id"]),
        model=str(device.get("type") or ""),
        nickname=str(device.get("carrierName") or ""),
        rolename="",
        watch_type=str(device.get("protocol") or ""),
        commands=_commands(device),
        features=_features(device),
    )


def _flags(device: dict[str, Any]) -> dict[str, Any]:
    flags = device.get("flags")
    return flags if isinstance(flags, dict) else {}


def _disconnected(device: dict[str, Any]) -> bool | None:
    value = _flags(device).get("isDisconnect")
    return value if isinstance(value, bool) else None


def _device_fields(device: dict[str, Any]) -> dict[str, Any]:
    """State read from the device itself rather than from its latest position."""
    flags = _flags(device)
    settings = device.get("settings") if isinstance(device.get("settings"), dict) else {}
    disconnected = _disconnected(device)
    battery_low = flags.get("isBatteryLow")
    in_or_out = flags.get("isInOrOut")
    sound_mode = settings.get("soundMode")
    return {
        "battery": coerce_int(device.get("battery")),
        "last_connection": _timestamp(device.get("lastConnection")),
        "connected": None if disconnected is None else not disconnected,
        "battery_low": battery_low if isinstance(battery_low, bool) else None,
        "in_safe_zone": {"in": True, "out": False}.get(in_or_out) if isinstance(in_or_out, str) else None,
        "reporting_interval": coerce_int(settings.get("frequency")),
        "sound_mode": sound_mode.lower() if isinstance(sound_mode, str) and sound_mode else None,
    }


def _state_from_position(
    watch: SaveFamilyWatch,
    device: dict[str, Any],
    position: Any,
    previous: SaveFamilyWatchState | None,
) -> SaveFamilyWatchState:
    fields = _device_fields(device)
    if not isinstance(position, dict):
        position = {}
    latitude = coerce_float(position.get("latitude"))
    longitude = coerce_float(position.get("longitude"))
    if latitude is None or longitude is None or (latitude == 0 and longitude == 0):
        # No position, or the (0, 0) "no fix" sentinel: keep the last one, like Classic, rather
        # than clearing the tracker or placing the watch in the Gulf of Guinea.
        return replace(previous or SaveFamilyWatchState(watch=watch), watch=watch, **fields)
    return SaveFamilyWatchState(
        watch=watch,
        latitude=latitude,
        longitude=longitude,
        accuracy=coerce_accuracy(position.get("hpe")),
        step_count=coerce_int(position.get("steps")),
        last_fix=_timestamp(position.get("positionDate")),
        raw_position={k: v for k, v in position.items() if k not in _PRIVATE_POSITION_KEYS},
        **fields,
    )
