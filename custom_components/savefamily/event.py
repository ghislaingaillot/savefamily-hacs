from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SaveFamilyConfigEntry
from .core.protocol import (
    ALARM_TYPE_DISCONNECT,
    ALARM_TYPE_OTHER,
    ALARM_TYPE_RECONNECT,
    ALARM_TYPES,
    SaveFamilyAlarm,
)
from .entity import SaveFamilyEntity, async_forget_removed_watches


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SaveFamilyConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    entities_by_did: dict[str, SaveFamilyAlarmEvent] = {}
    async_forget_removed_watches(hass, entry, entities_by_did)

    @callback
    def _async_handle_update() -> None:
        new_entities = []
        for did in coordinator.data:
            if did not in entities_by_did:
                entity = SaveFamilyAlarmEvent(coordinator, did)
                entities_by_did[did] = entity
                new_entities.append(entity)
        if new_entities:
            async_add_entities(new_entities)

    entry.async_on_unload(coordinator.async_add_listener(_async_handle_update))
    _async_handle_update()


class SaveFamilyAlarmEvent(SaveFamilyEntity, EventEntity):
    """Alarms reported by the watch (SOS, low battery, geofence, removal, fall...)."""

    _attr_translation_key = "alarm"
    _attr_icon = "mdi:alarm-light"
    _attr_event_types = [*ALARM_TYPES.values(), ALARM_TYPE_DISCONNECT, ALARM_TYPE_RECONNECT, ALARM_TYPE_OTHER]

    def __init__(self, coordinator, did: str) -> None:
        super().__init__(coordinator, did)
        self._attr_unique_id = f"{did}_alarm"
        # Listeners also run on failed refreshes with the previous data, and the poll that created
        # the entity reaches it twice: the alarms of a poll already handled are not replayed. Each
        # poll builds its own tuple, and alarm ids are not unique on Connect, so this compares the
        # tuple itself.
        self._handled_alarms: tuple[SaveFamilyAlarm, ...] = ()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # The poll that created this entity (a watch back, or taken over from another entry) may
        # carry alarms that it did not receive.
        self._async_trigger_new_alarms()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._async_trigger_new_alarms()
        super()._handle_coordinator_update()

    @callback
    def _async_trigger_new_alarms(self) -> None:
        if self._did not in self.coordinator.data:
            return
        new_alarms = self.snapshot.new_alarms
        if new_alarms is self._handled_alarms:
            return
        self._handled_alarms = new_alarms
        for alarm in new_alarms:
            attributes = alarm.as_dict()
            attributes.pop("type")
            self._trigger_event(alarm.type, attributes)
            # One state write per alarm, so several alarms in one poll all reach automations.
            self.async_write_ha_state()
