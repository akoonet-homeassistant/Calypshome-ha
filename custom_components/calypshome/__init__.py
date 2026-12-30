"""Integration Calyps'HOME (cloud Avidsen ou cle USB locale)."""
from __future__ import annotations

import logging

from pyneosol import NeosolError

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceEntry

from .api import CalypshomeApi, CalypshomeApiError, CalypshomeAuthError
from .const import (
    CONF_DEVICE_ID,
    CONF_LOGIN,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SHUTTERS,
    CONF_TRAVEL_TIMES,
    DEFAULT_FAVORITE,
    DEFAULT_TRAVEL_TIME,
    DOMAIN,
    LOCAL_TITLE,
    MODE_LOCAL,
)
from .entity import CalypshomeConfigEntry, CalypshomeData, entry_mode
from .local import CalypshomeLocalApi, describe_error

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.COVER,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: CalypshomeConfigEntry) -> bool:
    """Configure l'integration a partir d'une entree de configuration."""
    api: CalypshomeApi | CalypshomeLocalApi
    if entry_mode(entry) == MODE_LOCAL:
        api = CalypshomeLocalApi(hass, entry.data[CONF_PORT], entry.data[CONF_SHUTTERS])
        try:
            await api.async_connect()
        except NeosolError as err:
            raise ConfigEntryNotReady(describe_error(err)) from err
        # libere le port serie au dechargement, ou si la suite echoue
        entry.async_on_unload(api.async_close)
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

    # Une seule lecture pour toutes les plateformes ; en cas d'echec, Home Assistant reessaie.
    try:
        shutters = await api.get_shutters()
    except CalypshomeApiError as err:
        raise ConfigEntryNotReady(str(err)) from err
    if not shutters:
        _LOGGER.warning("Aucun volet trouve sur cette installation")

    travel_times = entry.options.get(CONF_TRAVEL_TIMES, {})
    entry.runtime_data = CalypshomeData(
        api,
        shutters,
        {
            s["id"]: {
                "open": DEFAULT_TRAVEL_TIME,
                "close": DEFAULT_TRAVEL_TIME,
                "favorite": DEFAULT_FAVORITE,
                **travel_times.get(str(s["id"]), {}),
            }
            for s in shutters
        },
    )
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


async def async_unload_entry(hass: HomeAssistant, entry: CalypshomeConfigEntry) -> bool:
    """Decharge l'integration."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: CalypshomeConfigEntry, device: DeviceEntry
) -> bool:
    """Autorise a supprimer l'appareil d'un volet qui n'est plus associe."""
    in_use = {(DOMAIN, entry.entry_id)} | {
        (DOMAIN, f"{entry.entry_id}_{s['id']}") for s in entry.runtime_data.shutters
    }
    return not device.identifiers & in_use


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Recharge l'integration quand sa configuration change."""
    await hass.config_entries.async_reload(entry.entry_id)
