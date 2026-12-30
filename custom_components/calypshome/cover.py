"""Plateforme cover pour Calyps'HOME."""
from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Any

from homeassistant.components.cover import (
    ATTR_CURRENT_POSITION,
    ATTR_POSITION,
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN, FAVORITE_ACTION
from .entity import CalypshomeConfigEntry, CalypshomeControlEntity

_LOGGER = logging.getLogger(__name__)

# Rafraichissement de la position estimee pendant un mouvement, en secondes.
POSITION_TICK = 1.0

# Ecart (en %) sous lequel un arret sur une position demandee est considere exact.
STOP_TOLERANCE = 3


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CalypshomeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Met en place les entites volet."""
    async_add_entities(
        CalypshomeCover(entry, shutter) for shutter in entry.runtime_data.shutters
    )


class CalypshomeCover(CalypshomeControlEntity, CoverEntity, RestoreEntity):
    """Un volet roulant Profalux pilote par le cloud Avidsen ou par la cle USB."""

    _attr_device_class = CoverDeviceClass.SHUTTER
    _attr_name = None
    # Aucun retour du volet : les deux sens restent proposes, meme si l'estimation dit
    # "ferme" alors que le volet n'a pas recu l'ordre.
    _attr_assumed_state = True
    _attr_supported_features = (
        CoverEntityFeature.OPEN
        | CoverEntityFeature.CLOSE
        | CoverEntityFeature.STOP
        | CoverEntityFeature.SET_POSITION
    )

    def __init__(self, entry: CalypshomeConfigEntry, shutter: dict) -> None:
        super().__init__(entry, shutter)
        self._attr_unique_id = f"{DOMAIN}_{self._object_id}"

        # Position estimee : 100 = ouvert, 0 = ferme. Inconnue au depart -> on suppose ouvert.
        self._position = 100
        self._move_dir = 0  # +1 ouverture, -1 fermeture, 0 a l'arret
        self._move_id = 0  # change a chaque depart ou arret
        self._move_start_ts = 0.0
        self._move_start_pos = 100
        self._target_pos = 100
        self._orders = 0  # ordres demandes, pas encore emis
        self._unsub_tick: CALLBACK_TYPE | None = None

    async def async_added_to_hass(self) -> None:
        """Enregistre l'entite et restaure la derniere position estimee."""
        await super().async_added_to_hass()
        self._data.covers[self._object_id] = self
        if last := await self.async_get_last_state():
            try:
                self._position = max(0, min(100, int(last.attributes[ATTR_CURRENT_POSITION])))
            except (KeyError, ValueError, TypeError):
                pass

    async def async_will_remove_from_hass(self) -> None:
        self._cancel_tick()
        self._data.covers.pop(self._object_id, None)

    # ----- proprietes -----

    @property
    def current_cover_position(self) -> int:
        return self._position

    @property
    def is_closed(self) -> bool:
        return self._position <= 0

    @property
    def is_opening(self) -> bool:
        return self._move_dir > 0

    @property
    def is_closing(self) -> bool:
        return self._move_dir < 0

    # ----- commandes -----

    async def _async_send(self, action: str) -> bool:
        """Envoie un ordre ; en mode local, il peut attendre son tour."""
        self._orders += 1
        try:
            return await self.async_send_action(action)
        finally:
            self._orders -= 1

    async def async_open_cover(self, **kwargs: Any) -> None:
        if await self._async_send("OPEN"):
            self._start_move(+1, target=100)

    async def async_close_cover(self, **kwargs: Any) -> None:
        if await self._async_send("CLOSE"):
            self._start_move(-1, target=0)

    async def async_stop_cover(self, **kwargs: Any) -> None:
        if await self._async_send("STOP"):
            self._finish_move()

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        target = kwargs[ATTR_POSITION]
        self._update_position()
        if target == self._position:
            if self._move_dir:
                await self.async_stop_cover()
            return
        direction = +1 if target > self._position else -1
        if await self._async_send("OPEN" if direction > 0 else "CLOSE"):
            self._start_move(direction, target=target)

    async def async_go_favorite(self) -> None:
        """Rappelle la position favorite du moteur et recale la position estimee."""
        if await self._async_send(FAVORITE_ACTION):
            self._finish_move(self._settings["favorite"])

    # ----- estimation de position par minuterie -----

    def _start_move(self, direction: int, target: int) -> None:
        self._update_position()  # fige la position courante avant de repartir
        self._move_id += 1
        self._move_dir = direction
        self._move_start_ts = time.monotonic()
        self._move_start_pos = self._position
        self._target_pos = target
        self._schedule_tick()
        self.async_write_ha_state()

    def _travel_time(self) -> int:
        """Duree d'une course complete dans le sens en cours, selon les reglages."""
        return max(self._settings["open" if self._move_dir > 0 else "close"], 1)

    def _update_position(self) -> None:
        if not self._move_dir:
            return
        elapsed = time.monotonic() - self._move_start_ts
        moved = elapsed / self._travel_time() * 100 * self._move_dir
        self._position = max(0, min(100, round(self._move_start_pos + moved)))

    def _schedule_tick(self) -> None:
        """Prochain rafraichissement : dans 1 s, ou pile a l'arrivee si elle est avant."""
        self._cancel_tick()
        distance = abs(self._target_pos - self._move_start_pos)
        arrival = self._move_start_ts + distance / 100 * self._travel_time()
        remaining = arrival - time.monotonic()
        delay = min(POSITION_TICK, remaining) if remaining > 0 else POSITION_TICK
        self._unsub_tick = async_call_later(self.hass, delay, self._async_tick)

    def _cancel_tick(self) -> None:
        if self._unsub_tick is not None:
            self._unsub_tick()
            self._unsub_tick = None

    @callback
    def _async_tick(self, _now: datetime | None) -> None:
        self._cancel_tick()
        if not self._move_dir:
            return
        self._update_position()
        # Si un ordre plus recent attend son tour, rien a faire : un STOP le remplacerait
        # dans la file.
        if (self._position - self._target_pos) * self._move_dir >= 0 and not self._orders:
            if self._target_pos in (0, 100):
                self._finish_move()  # le moteur s'arrete seul en butee
                return
            self._entry.async_create_task(self.hass, self._async_stop_at_target())
        self._schedule_tick()
        self.async_write_ha_state()

    async def _async_stop_at_target(self) -> None:
        """Arrete le volet sur une position intermediaire."""
        move_id, target, direction = self._move_id, self._target_pos, self._move_dir
        try:
            sent = await self._async_send("STOP")
        except HomeAssistantError as err:
            _LOGGER.warning("%s : arret a %s %% impossible (%s)", self.entity_id, target, err)
            if self._move_id == move_id:
                # le volet continue jusqu'a sa butee : l'estimation aussi
                self._start_move(direction, target=100 if direction > 0 else 0)
            return
        if sent and self._move_id == move_id:
            self._update_position()
            near = abs(self._position - target) <= STOP_TOLERANCE
            self._finish_move(target if near else None)

    def _finish_move(self, position: int | None = None) -> None:
        """Termine le mouvement, sur une position connue ou sur l'estimation."""
        self._cancel_tick()
        self._update_position()
        self._move_id += 1
        self._move_dir = 0
        if position is not None:
            self._position = position
        self.async_write_ha_state()
