"""Plateforme binary_sensor pour Calyps'HOME : lien avec la cle USB."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import hub_device_info
from .local import CalypshomeLocalApi


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Cree le capteur de connexion de la cle, en mode local seulement."""
    api = hass.data[DOMAIN][entry.entry_id]
    if isinstance(api, CalypshomeLocalApi):
        async_add_entities([CalypshomeDongleSensor(api, entry)])
        return
    # retour au cloud : le capteur n'a plus de sens
    registry = er.async_get(hass)
    if entity_id := registry.async_get_entity_id(
        Platform.BINARY_SENSOR, DOMAIN, dongle_unique_id(entry)
    ):
        registry.async_remove(entity_id)


def dongle_unique_id(entry: ConfigEntry) -> str:
    """Identifiant unique du capteur de la cle."""
    return f"{DOMAIN}_{entry.entry_id}_dongle"


class CalypshomeDongleSensor(BinarySensorEntity):
    """La cle USB repond-elle ? Reste disponible quand les volets ne le sont plus."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "dongle"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, api: CalypshomeLocalApi, entry: ConfigEntry) -> None:
        self._api = api
        self._attr_unique_id = dongle_unique_id(entry)
        self._attr_device_info = hub_device_info(entry)

    @property
    def is_on(self) -> bool:
        return self._api.available

    async def async_added_to_hass(self) -> None:
        """Suit la disponibilite de la cle."""
        self.async_on_remove(self._api.async_add_listener(self.async_write_ha_state))
