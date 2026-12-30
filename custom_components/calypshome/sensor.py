"""Plateforme sensor pour Calyps'HOME : mode de pilotage."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MODE_CLOUD, MODE_LOCAL
from .entity import entry_mode, hub_device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Cree le capteur de mode."""
    async_add_entities([CalypshomeModeSensor(entry)])


class CalypshomeModeSensor(SensorEntity):
    """Indique si les volets sont pilotes en local ou par le cloud."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "control_mode"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_options = [MODE_LOCAL, MODE_CLOUD]

    def __init__(self, entry: ConfigEntry) -> None:
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_mode"
        self._attr_device_info = hub_device_info(entry)
        # changer de mode recharge l'integration : la valeur est donc fixe ici
        self._attr_native_value = entry_mode(entry)
