"""Donnees partagees et entites de base."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .api import CalypshomeApi, CalypshomeApiError, CalypshomeAuthError
from .const import CONF_MODE, DOMAIN, MODE_CLOUD, MODE_LOCAL

if TYPE_CHECKING:
    from .cover import CalypshomeCover
    from .local import CalypshomeLocalApi

_LOGGER = logging.getLogger(__name__)


@dataclass
class CalypshomeData:
    """Etat d'une installation, partage entre ses plateformes."""

    api: CalypshomeApi | CalypshomeLocalApi
    shutters: list[dict[str, Any]]
    # reglages par volet : {"open": s, "close": s, "favorite": %}
    settings: dict[int | str, dict[str, int]]
    covers: dict[int | str, CalypshomeCover] = field(default_factory=dict)


type CalypshomeConfigEntry = ConfigEntry[CalypshomeData]


def entry_mode(entry: ConfigEntry) -> str:
    """Mode de pilotage ; les entrees anciennes sont en cloud."""
    return entry.data.get(CONF_MODE, MODE_CLOUD)


def settings_signal(entry: ConfigEntry) -> str:
    """Signal emis quand les reglages changent par le menu Options."""
    return f"{DOMAIN}_{entry.entry_id}_settings"


def hub_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Appareil principal ; son modele indique le mode de pilotage."""
    local = entry_mode(entry) == MODE_LOCAL
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name="Calyps'HOME",
        manufacturer="Stella / Profalux" if local else "Avidsen",
        model="Neosol 868 USB (local)" if local else "Calyps'HOME (cloud)",
    )


class CalypshomeShutterEntity(Entity):
    """Entite rattachee a l'appareil d'un volet."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: CalypshomeConfigEntry, shutter: dict[str, Any]) -> None:
        self._entry = entry
        self._data = entry.runtime_data
        self._api = self._data.api
        self._object_id = shutter["id"]
        self._settings = self._data.settings[self._object_id]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_{self._object_id}")},
            name=shutter["name"],
            manufacturer="Profalux / Avidsen",
            model="Volet Neosol 868",
        )


class CalypshomeControlEntity(CalypshomeShutterEntity):
    """Entite qui commande un volet : indisponible si la cle USB ne repond plus."""

    @property
    def available(self) -> bool:
        return self._api.available

    async def async_added_to_hass(self) -> None:
        """Suit la disponibilite de la cle USB."""
        await super().async_added_to_hass()
        self.async_on_remove(self._api.async_add_listener(self.async_write_ha_state))

    async def async_send_action(self, action: str) -> bool:
        """Envoie un ordre ; un echec est signale a l'utilisateur.

        Renvoie False si un ordre plus recent a remplace celui-ci.
        """
        try:
            return await self._api.send_action(self._object_id, action)
        except CalypshomeApiError as err:
            if isinstance(err, CalypshomeAuthError):
                self._entry.async_start_reauth(self.hass)
            _LOGGER.warning("%s : commande %s non envoyee : %s", self.entity_id, action, err)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="command_failed"
            ) from err
