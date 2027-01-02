"""Plateforme number pour Calyps'HOME : reglages de chaque volet."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode, RestoreNumber
from homeassistant.const import PERCENTAGE, EntityCategory, Platform, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN, FAVORITE_ACTION, MAX_TRAVEL_TIME, MIN_TRAVEL_TIME
from .entity import (
    CalypshomeConfigEntry,
    CalypshomeShutterEntity,
    hub_device_info,
    settings_signal,
)
from .local import MAX_SEND_GAP, MIN_SEND_GAP, CalypshomeLocalApi


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CalypshomeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Cree les reglages de chaque volet, et celui de la cle en mode local."""
    entities: list[NumberEntity] = []
    for shutter in entry.runtime_data.shutters:
        entities.append(CalypshomeTravelNumber(entry, shutter, "open"))
        entities.append(CalypshomeTravelNumber(entry, shutter, "close"))
        if FAVORITE_ACTION in shutter["actions"]:
            entities.append(CalypshomeFavoriteNumber(entry, shutter))

    api = entry.runtime_data.api
    if isinstance(api, CalypshomeLocalApi):
        entities.append(CalypshomeSendGapNumber(api, entry))
    else:
        # retour au cloud : ce reglage n'a plus de sens
        registry = er.async_get(hass)
        if entity_id := registry.async_get_entity_id(
            Platform.NUMBER, DOMAIN, send_gap_unique_id(entry)
        ):
            registry.async_remove(entity_id)
    async_add_entities(entities)


def send_gap_unique_id(entry: CalypshomeConfigEntry) -> str:
    """Identifiant unique de la pause entre deux volets."""
    return f"{DOMAIN}_{entry.entry_id}_send_gap"


class CalypshomeSettingNumber(CalypshomeShutterEntity, NumberEntity, RestoreEntity):
    """Reglage d'un volet, lu en direct par l'estimation de position."""

    _attr_native_step = 1
    _attr_entity_category = EntityCategory.CONFIG
    _key: str

    @property
    def native_value(self) -> int:
        return self._settings[self._key]

    async def async_set_native_value(self, value: float) -> None:
        self._settings[self._key] = int(value)
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        """Restaure la derniere valeur connue au demarrage."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, settings_signal(self._entry), self.async_write_ha_state
            )
        )
        if last := await self.async_get_last_state():
            try:
                self._settings[self._key] = int(float(last.state))
            except (ValueError, OverflowError):  # "unknown", "unavailable"...
                pass


class CalypshomeTravelNumber(CalypshomeSettingNumber):
    """Temps de course (montee ou descente) d'un volet."""

    _attr_native_min_value = MIN_TRAVEL_TIME
    _attr_native_max_value = MAX_TRAVEL_TIME
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_mode = NumberMode.BOX

    def __init__(self, entry: CalypshomeConfigEntry, shutter: dict, direction: str) -> None:
        super().__init__(entry, shutter)
        self._key = direction  # "open" ou "close"
        self._attr_translation_key = (
            "travel_time_up" if direction == "open" else "travel_time_down"
        )
        self._attr_unique_id = f"{DOMAIN}_{self._object_id}_travel_{direction}"


class CalypshomeFavoriteNumber(CalypshomeSettingNumber):
    """Pourcentage correspondant a la position favorite du volet."""

    _attr_translation_key = "favorite_position_percent"
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER
    _key = "favorite"

    def __init__(self, entry: CalypshomeConfigEntry, shutter: dict) -> None:
        super().__init__(entry, shutter)
        self._attr_unique_id = f"{DOMAIN}_{self._object_id}_fav_pct"


class CalypshomeSendGapNumber(RestoreNumber):
    """Pause entre deux ordres emis par la cle USB, prise en compte tout de suite."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "send_gap"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = MIN_SEND_GAP
    _attr_native_max_value = MAX_SEND_GAP
    _attr_native_step = 0.5
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_mode = NumberMode.BOX

    def __init__(self, api: CalypshomeLocalApi, entry: CalypshomeConfigEntry) -> None:
        self._api = api
        self._attr_unique_id = send_gap_unique_id(entry)
        self._attr_device_info = hub_device_info(entry)

    @property
    def native_value(self) -> float:
        return self._api.send_gap

    async def async_set_native_value(self, value: float) -> None:
        self._api.send_gap = value
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        """Restaure la derniere valeur choisie."""
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self._api.send_gap = max(MIN_SEND_GAP, min(MAX_SEND_GAP, last.native_value))
