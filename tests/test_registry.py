"""Device registry helpers on the single-entry device registry (Home Assistant 2026.8 and later).

The test environment runs Home Assistant 2024.5, whose registry the other tests use; this fake has
only the methods of the newer registry.
"""

from __future__ import annotations

from typing import Any

from custom_components.savefamily.const import DOMAIN
from custom_components.savefamily.registry import (
    async_get_watch_device,
    async_release_watch_device,
    single_entry_devices,
)


class SingleEntryDeviceRegistry:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any, ...]] = []

    def async_get_device_by_identifier(self, identifier: tuple[str, str], config_entry_id: str) -> str:
        self.calls.append(("get", identifier, config_entry_id))
        return "device"

    def async_remove_device(self, device_id: str) -> None:
        self.calls.append(("remove", device_id))

    def async_get_device(self, **kwargs: Any) -> None:
        raise AssertionError("deprecated since Home Assistant 2026.8")

    def async_update_device(self, device_id: str, **kwargs: Any) -> None:
        raise AssertionError("remove_config_entry_id is deprecated since Home Assistant 2026.8")


def test_single_entry_registry_uses_the_entry_scoped_calls() -> None:
    registry = SingleEntryDeviceRegistry()

    assert single_entry_devices(registry)
    assert async_get_watch_device(registry, "111", "entry") == "device"
    async_release_watch_device(registry, "device-id", "entry")

    assert registry.calls == [("get", (DOMAIN, "111"), "entry"), ("remove", "device-id")]
