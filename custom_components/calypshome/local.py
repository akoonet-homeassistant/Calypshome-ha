"""Client local : pilotage direct des volets par la cle USB 868 MHz (dongle Neosol).

La cle ne fait qu'emettre : une commande acceptee signifie qu'une trame est partie,
jamais qu'un volet a bouge. La position reste donc estimee, comme en mode cloud.
"""
from __future__ import annotations

import asyncio
import logging
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from pyneosol import Action, Dongle, DongleNotFoundError, NeosolError, find_ports

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval

from .api import CalypshomeApiError
from .const import FAVORITE_ACTION

_LOGGER = logging.getLogger(__name__)

# Verification periodique du lien avec la cle (commande "AT", n'emet aucune trame radio).
CHECK_INTERVAL = timedelta(seconds=60)

OPEN_RETRIES = 3
OPEN_RETRY_DELAY = 0.3

# Pause entre deux emissions, en secondes. La cle repond "OK" sans attendre la fin de
# l'emission radio : des ordres trop rapproches se perdent. La bonne valeur depend de
# l'installation : elle se regle par l'entite number de l'appareil principal.
DEFAULT_SEND_GAP = 2.0
MIN_SEND_GAP = 0.5
MAX_SEND_GAP = 10.0

# Ordres renvoyes une seconde fois apres une commande groupee. Le volet n'accuse jamais
# reception ; la box d'origine repete elle aussi ses ordres de mouvement.
REPEATED_ACTIONS = ("OPEN", "CLOSE")

ACTIONS: dict[str, Action] = {
    "OPEN": Action.OPEN,
    "CLOSE": Action.CLOSE,
    "STOP": Action.STOP,
    FAVORITE_ACTION: Action.FAVOURITE,
}


def dongle_uid(serial_number: str) -> str:
    """Identifiant stable derive du numero de serie, sans l'exposer."""
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"neosol-{serial_number}").hex[:12]


def describe_error(err: NeosolError) -> str:
    """Resume une erreur sans le chemin du port, qui contient le numero de serie."""
    if isinstance(err, DongleNotFoundError):
        return "cle USB absente, ou port deja utilise"
    return f"la cle USB ne repond pas correctement ({type(err).__name__})"


def _by_id(device: str) -> str:
    """Chemin /dev/serial/by-id equivalent : stable si la cle change de port USB."""
    base = "/dev/serial/by-id"
    target = os.path.realpath(device)
    try:
        for item in os.scandir(base):
            if item.is_symlink() and os.path.realpath(item.path) == target:
                return item.path
    except OSError:  # aucun port serie, ou cle debranchee pendant la lecture
        pass
    return device


async def async_stable_path(hass: HomeAssistant, device: str) -> str:
    """Version asynchrone de _by_id."""
    return await hass.async_add_executor_job(_by_id, device)


async def async_detected_ports(hass: HomeAssistant) -> list[str]:
    """Liste les ports sur lesquels une cle Neosol semble branchee."""
    return [await async_stable_path(hass, port.device) for port in await find_ports()]


async def async_open_dongle(port: str) -> Dongle:
    """Ouvre la cle, en laissant au systeme le temps de liberer le port.

    Apres une fermeture (fin de configuration, rechargement), le verrou du port
    met un court instant a disparaitre.
    """
    for _ in range(OPEN_RETRIES):
        try:
            return await Dongle.open(port)
        except DongleNotFoundError:
            await asyncio.sleep(OPEN_RETRY_DELAY)
    return await Dongle.open(port)


@dataclass(eq=False)
class _Order:
    """Ordre en attente d'emission."""

    channel: int
    action: str
    done: asyncio.Future[bool]


class CalypshomeLocalApi:
    """Meme interface que CalypshomeApi, mais par la cle USB."""

    def __init__(self, hass: HomeAssistant, port: str, shutters: list[dict]) -> None:
        self._hass = hass
        self._port = port
        self._shutters = shutters
        self._channels = {s["id"]: s["channel"] for s in shutters}
        self._dongle: Dongle | None = None
        self._connect_lock = asyncio.Lock()
        self._listeners: set[Callable[[], None]] = set()
        self._unsub_check: CALLBACK_TYPE | None = None
        self._closed = False
        self._pending: list[_Order] = []
        self.send_gap = DEFAULT_SEND_GAP
        self._repeats: dict[int, str] = {}  # canal -> ordre a renvoyer
        self._sender: asyncio.Task[None] | None = None
        self._next_send = 0.0
        self.available = False

    @property
    def dongle(self) -> Dongle | None:
        """Cle ouverte, reutilisee par le flux de reconfiguration."""
        return self._dongle

    async def async_connect(self) -> None:
        """Ouvre la cle. Leve NeosolError si elle est absente ou non reconnue."""
        await self._ensure_dongle()
        self._unsub_check = async_track_time_interval(
            self._hass, self._async_check, CHECK_INTERVAL
        )

    async def async_close(self) -> None:
        """Libere le port serie."""
        self._closed = True
        if self._unsub_check is not None:
            self._unsub_check()
            self._unsub_check = None
        if self._sender is not None:
            self._sender.cancel()
            await asyncio.wait([self._sender])
        self._discard(self._pending)
        async with self._connect_lock:
            await self._drop()

    async def get_shutters(self) -> list[dict]:
        """Volets associes a un canal de la cle."""
        return [
            {"id": s["id"], "name": s["name"], "actions": list(ACTIONS)}
            for s in self._shutters
        ]

    async def send_action(self, object_id: int | str, action: str) -> bool:
        """Met une action en file et attend son emission.

        Renvoie False si un ordre plus recent pour le meme volet a remplace celui-ci avant
        son depart. Leve CalypshomeApiError si l'emission a echoue.
        """
        channel = self._channels.get(object_id)
        if channel is None or action not in ACTIONS:
            raise CalypshomeApiError(f"volet ou action inconnus : {object_id} {action}")
        if self._closed:
            return False
        # Un seul ordre en attente par volet : apres un STOP, une fermeture encore en
        # file ne doit plus partir.
        self._discard([o for o in self._pending if o.channel == channel])
        self._repeats.pop(channel, None)
        order = _Order(channel, action, self._hass.loop.create_future())
        self._pending.append(order)
        if self._sender is None or self._sender.done():
            self._sender = self._hass.async_create_background_task(
                self._async_send_pending(), "calypshome file d'attente"
            )
        return await order.done

    def _discard(self, orders: list[_Order]) -> None:
        """Retire des ordres de la file sans les emettre."""
        for order in list(orders):
            self._pending.remove(order)
            if not order.done.done():
                order.done.set_result(False)

    async def _async_send_pending(self) -> None:
        """Emet les ordres un par un, espaces de send_gap, les STOP d'abord.

        Apres une commande groupee, chaque ordre de mouvement est emis une seconde fois.
        """
        loop = self._hass.loop
        self._repeats.clear()
        grouped = False
        while self._pending or self._repeats:
            # attendre avant de choisir : un STOP arrive entre-temps passe devant
            if (delay := self._next_send - loop.time()) > 0:
                await asyncio.sleep(delay)
                continue
            if self._pending:
                order = next((o for o in self._pending if o.action == "STOP"), self._pending[0])
                self._pending.remove(order)
                if not order.done.done():  # sinon, appelant annule
                    await self._async_send_order(order)
                    grouped = grouped or len(self._repeats) > 1
                continue
            if not grouped:  # un volet commande seul n'est pas repete
                break
            channel = next(iter(self._repeats))
            action = self._repeats.pop(channel)
            try:
                await self._async_emit(channel, action)
            except NeosolError as err:
                _LOGGER.debug("Repetition non emise : %s", describe_error(err))
            finally:
                self._next_send = loop.time() + self.send_gap
        self._repeats.clear()

    async def _async_send_order(self, order: _Order) -> None:
        """Emet un ordre et rend compte a son appelant."""
        error: Exception | None = None
        try:
            await self._async_emit(order.channel, order.action)
        except NeosolError as err:
            error = CalypshomeApiError(describe_error(err))
        except Exception as err:  # noqa: BLE001 - les ordres suivants doivent partir
            _LOGGER.exception("Erreur inattendue de la cle USB")
            error = CalypshomeApiError(f"cle USB : {err!r}")
        finally:
            self._next_send = self._hass.loop.time() + self.send_gap
            if not order.done.done():
                if error is None:
                    order.done.set_result(True)
                else:
                    order.done.set_exception(error)
        # un ordre plus recent a pu arriver pendant l'emission : ne pas repeter l'ancien
        if (
            error is None
            and order.action in REPEATED_ACTIONS
            and not any(o.channel == order.channel for o in self._pending)
        ):
            self._repeats[order.channel] = order.action

    async def _async_emit(self, channel: int, action: str) -> None:
        """Emet une trame. En cas de panne du lien, rouvre la cle et reessaie une fois."""
        for attempt in (1, 2):
            dongle: Dongle | None = None
            try:
                dongle = await self._ensure_dongle()
                await dongle.send(channel, ACTIONS[action])
            except NeosolError:
                await self._async_failed(dongle)
                if attempt == 2:
                    raise
            else:
                return

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Previent les entites quand la cle devient (in)disponible."""
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    # ----- lien avec la cle -----

    async def _ensure_dongle(self) -> Dongle:
        async with self._connect_lock:
            if self._closed:
                raise NeosolError("client ferme")
            if self._dongle is None:
                self._dongle = await async_open_dongle(self._port)
                self._set_available(True)
            return self._dongle

    async def _async_failed(self, dongle: Dongle | None) -> None:
        """Abandonne la cle fautive, sauf si elle a deja ete remplacee entre-temps."""
        async with self._connect_lock:
            if self._dongle is dongle:
                await self._drop()

    async def _drop(self) -> None:
        dongle, self._dongle = self._dongle, None
        if dongle is not None:
            await dongle.close()
        self._set_available(False)

    async def _async_check(self, _now: datetime) -> None:
        dongle: Dongle | None = None
        try:
            dongle = await self._ensure_dongle()
            if await dongle.ping():
                return
        except NeosolError as err:
            _LOGGER.debug("Verification : %s", describe_error(err))
        await self._async_failed(dongle)

    @callback
    def _set_available(self, available: bool) -> None:
        if self.available == available:
            return
        self.available = available
        if not self._closed:
            if available:
                _LOGGER.info("Cle USB connectee")
            else:
                _LOGGER.warning("Cle USB deconnectee")
        for listener in list(self._listeners):
            listener()
