"""Integration Calyps'HOME (cloud Avidsen ou cle USB locale)."""
from __future__ import annotations

import logging

from pyneosol import NeosolError

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import CalypshomeApi, CalypshomeApiError, CalypshomeAuthError
from .const import (
    CONF_DEVICE_ID,
    CONF_LOGIN,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SHUTTERS,
    DOMAIN,
    LOCAL_TITLE,
    MODE_LOCAL,
)
from .entity import entry_mode
from .local import CalypshomeLocalApi

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.COVER,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Configure l'integration a partir d'une entree de configuration."""
    api: CalypshomeApi | CalypshomeLocalApi
    if entry_mode(entry) == MODE_LOCAL:
        api = CalypshomeLocalApi(hass, entry.data[CONF_PORT], entry.data[CONF_SHUTTERS])
        try:
            await api.async_connect()
        except NeosolError as err:
            raise ConfigEntryNotReady(f"Cle USB : {err}") from err
    else:
        session = async_get_clientsession(hass)
        api = CalypshomeApi(
            session,
            entry.data[CONF_LOGIN],
            entry.data[CONF_PASSWORD],
            entry.data.get(CONF_DEVICE_ID),
        )
        try:
            await api.authenticate()
        except CalypshomeAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except CalypshomeApiError as err:
            raise ConfigEntryNotReady(str(err)) from err

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = api
    _async_sync_title(hass, entry)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


@callback
def _async_sync_title(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Affiche le mode local dans le titre, sans toucher a un titre personnalise."""
    login = entry.data.get(CONF_LOGIN)
    if login is None:
        return
    local_title = f"{LOCAL_TITLE} · {login}"
    if entry_mode(entry) == MODE_LOCAL:
        current, wanted = login, local_title
    else:
        current, wanted = local_title, login
    if entry.title == current:
        hass.config_entries.async_update_entry(entry, title=wanted)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Decharge l'integration."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        api = hass.data[DOMAIN].pop(entry.entry_id, None)
        if isinstance(api, CalypshomeLocalApi):
            # libere le port serie avant un eventuel rechargement
            await api.async_close()
    return unload_ok


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Recharge l'integration quand sa configuration change."""
    await hass.config_entries.async_reload(entry.entry_id)
