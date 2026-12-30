"""Integration Calyps'HOME (cloud Avidsen ou cle USB locale)."""
from __future__ import annotations

import logging

from pyneosol import NeosolError

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import CalypshomeApi, CalypshomeApiError, CalypshomeAuthError
from .const import (
    CONF_LOGIN,
    CONF_MODE,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SHUTTERS,
    DOMAIN,
    MODE_CLOUD,
    MODE_LOCAL,
)
from .local import CalypshomeLocalApi

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.COVER, Platform.BUTTON, Platform.NUMBER]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Configure l'integration a partir d'une entree de configuration."""
    api: CalypshomeApi | CalypshomeLocalApi
    if entry.data.get(CONF_MODE, MODE_CLOUD) == MODE_LOCAL:
        api = CalypshomeLocalApi(hass, entry.data[CONF_PORT], entry.data[CONF_SHUTTERS])
        try:
            await api.async_connect()
        except NeosolError as err:
            raise ConfigEntryNotReady(f"Cle USB : {err}") from err
    else:
        session = async_get_clientsession(hass)
        api = CalypshomeApi(session, entry.data[CONF_LOGIN], entry.data[CONF_PASSWORD])
        try:
            await api.authenticate()
        except CalypshomeAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except CalypshomeApiError as err:
            raise ConfigEntryNotReady(str(err)) from err

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = api

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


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
