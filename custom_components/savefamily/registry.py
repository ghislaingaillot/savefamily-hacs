"""Device registry calls that work before and after devices became single-entry.

Home Assistant 2026.8 gives each device a single config entry: identifiers are unique per entry
only, `async_get_device()` and `async_update_device(remove_config_entry_id=...)` are deprecated
(removed in 2027.8), and a device that several entries shared is split into one device per entry.
Before that, a watch listed by two accounts had one device linked to both entries. The minimum
supported version (hacs.json) still has the old registry, so both are handled.
"""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN


def single_entry_devices(device_reg: dr.DeviceRegistry) -> bool:
    """Whether each device belongs to one config entry (Home Assistant 2026.8 and later)."""
    return hasattr(device_reg, "async_get_device_by_identifier")


@callback
def async_get_watch_device(device_reg: dr.DeviceRegistry, did: str, entry_id: str) -> dr.DeviceEntry | None:
    """The watch's device of this entry (before 2026.8, the device every entry shares)."""
    if single_entry_devices(device_reg):
        return device_reg.async_get_device_by_identifier((DOMAIN, did), entry_id)
    return device_reg.async_get_device(identifiers={(DOMAIN, did)})


@callback
def async_release_watch_device(device_reg: dr.DeviceRegistry, device_id: str, entry_id: str) -> None:
    """Drop this entry's device of a watch that left its account.

    Before 2026.8 only this entry's link is removed, since another entry (a second parent account)
    may share the device; the registry removes the device once no entry is left. Since 2026.8 the
    device belongs to this entry only.
    """
    if single_entry_devices(device_reg):
        device_reg.async_remove_device(device_id)
    else:
        device_reg.async_update_device(device_id, remove_config_entry_id=entry_id)
