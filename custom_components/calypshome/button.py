"""Plateforme button pour Calyps'HOME : rappel de la position favorite."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, FAVORITE_ACTION
from .entity import CalypshomeConfigEntry, CalypshomeControlEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CalypshomeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Cree un bouton 'Position favorite' par volet qui la gere."""
    async_add_entities(
        CalypshomeFavoriteButton(entry, shutter)
        for shutter in entry.runtime_data.shutters
        if FAVORITE_ACTION in shutter["actions"]
    )


class CalypshomeFavoriteButton(CalypshomeControlEntity, ButtonEntity):
    """Bouton qui rappelle la position favorite memorisee dans le moteur."""

    _attr_translation_key = "favorite_position"

    def __init__(self, entry: CalypshomeConfigEntry, shutter: dict) -> None:
        super().__init__(entry, shutter)
        self._attr_unique_id = f"{DOMAIN}_{self._object_id}_fav"

    async def async_press(self) -> None:
        """Rappelle la position favorite et recale la position estimee du volet."""
        if cover := self._data.covers.get(self._object_id):
            await cover.async_go_favorite()
        else:
            # entite volet desactivee : envoi direct, sans position a recaler
            await self.async_send_action(FAVORITE_ACTION)
