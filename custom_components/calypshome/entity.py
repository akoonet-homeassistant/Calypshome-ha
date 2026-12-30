"""Appareil representant l'installation (la cle USB ou le cloud)."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo

from .const import CONF_MODE, DOMAIN, MODE_CLOUD, MODE_LOCAL


def entry_mode(entry: ConfigEntry) -> str:
    """Mode de pilotage ; les entrees anciennes sont en cloud."""
    return entry.data.get(CONF_MODE, MODE_CLOUD)


def hub_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Appareil principal ; son modele indique le mode de pilotage."""
    local = entry_mode(entry) == MODE_LOCAL
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name="Calyps'HOME",
        manufacturer="Stellal / Profalux" if local else "Avidsen",
        model="Neosol 868 USB (local)" if local else "Calyps'HOME (cloud)",
    )
