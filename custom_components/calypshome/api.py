"""Client pour l'API cloud Calyps'HOME / Avidsen."""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Callable
from typing import Any

import aiohttp
from yarl import URL

from .const import BASE_URL, LOGIN_PATH, OBJECTS_PATH, SHUTTER_TYPE

_LOGGER = logging.getLogger(__name__)

TIMEOUT = aiohttp.ClientTimeout(total=20)

# Le JWT expire ~6 h apres la connexion : on le renouvelle 10 minutes avant.
TOKEN_MAX_AGE = 6 * 3600 - 600


class CalypshomeApiError(Exception):
    """Erreur generique : la commande ou la lecture n'a pas abouti."""


class CalypshomeAuthError(CalypshomeApiError):
    """Erreur d'authentification (identifiants invalides)."""


class CalypshomeDeviceLimitError(CalypshomeAuthError):
    """Le compte a atteint son nombre maximal d'appareils ("too_much_mobiles")."""


class CalypshomeApi:
    """Client asynchrone de l'API Calyps'HOME cloud."""

    # Meme interface que le client local ; le cloud n'a pas de suivi de disponibilite.
    available = True

    def __init__(
        self,
        session: aiohttp.ClientSession,
        login: str,
        password: str,
        device_id: str | None = None,
    ) -> None:
        self._session = session
        self._login = login
        self._password = password
        self._token: str | None = None
        self._token_ts = 0.0
        self._auth_lock = asyncio.Lock()
        # deviceID STABLE derive du login : deterministe, donc identique a chaque
        # demarrage. Cela evite d'enregistrer un nouvel appareil a chaque fois
        # (erreur "too_much_mobiles"), tout en gardant un appareil dedie a Home
        # Assistant et sans exposer d'identifiant personnel.
        self._device_id = device_id or str(
            uuid.uuid5(uuid.NAMESPACE_DNS, f"ha-calypshome-{login}")
        ).upper()
        self._headers = {
            "Content-Type": "application/json;charset=utf-8",
            "Accept": "application/json, text/plain, */*",
            "User-Agent": "CalypsHome/61 CFNetwork/3860.600.12 Darwin/25.5.0",
        }

    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Sans objet en mode cloud."""
        return lambda: None

    async def authenticate(self) -> None:
        """Recupere un token JWT."""
        payload = {
            "login": self._login,
            "password": self._password,
            "stayConnected": "on",
            "deviceID": self._device_id,
            "deviceOS": "IOS",
            "deviceType": "iPhone18,3",
        }
        try:
            async with self._session.post(
                f"{BASE_URL}{LOGIN_PATH}", json=payload, headers=self._headers, timeout=TIMEOUT
            ) as resp:
                if resp.status in (401, 403):
                    if "too_much_mobiles" in await resp.text():
                        raise CalypshomeDeviceLimitError(
                            "Trop d'appareils sur le compte Calyps'HOME"
                        )
                    raise CalypshomeAuthError(f"Login refuse (HTTP {resp.status})")
                if resp.status != 200:
                    raise CalypshomeApiError(
                        f"Login HTTP {resp.status} : {(await resp.text())[:200]}"
                    )
                data = await resp.json()
        # TimeoutError n'est pas une ClientError, et un JSON invalide est une ValueError
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise CalypshomeApiError(f"Erreur reseau login : {err!r}") from err

        token = data.get("token") if isinstance(data, dict) else None
        if not token:
            raise CalypshomeAuthError("Pas de token dans la reponse de login")
        self._token = token
        self._token_ts = time.monotonic()
        _LOGGER.debug("Authentification reussie")

    async def _async_token(self, refused: str | None = None) -> str:
        """Token valide ; un seul renouvellement a la fois, meme pour onze volets."""
        async with self._auth_lock:
            if (
                self._token is None
                or self._token == refused
                or time.monotonic() - self._token_ts > TOKEN_MAX_AGE
            ):
                await self.authenticate()
            assert self._token is not None
            return self._token

    async def _async_request(self, method: str, url: str, payload: Any = None) -> Any:
        """Requete authentifiee ; se reconnecte une fois si le token est refuse."""
        refused: str | None = None
        for attempt in (1, 2):
            token = await self._async_token(refused)
            try:
                async with self._session.request(
                    method,
                    url,
                    json=payload,
                    headers={**self._headers, "Authorization": f"Bearer {token}"},
                    timeout=TIMEOUT,
                ) as resp:
                    if resp.status == 401 and attempt == 1:
                        refused = token
                        continue
                    if resp.status != 200:
                        raise CalypshomeApiError(
                            f"{method} HTTP {resp.status} : {(await resp.text())[:200]}"
                        )
                    return await resp.json() if method == "GET" else None
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                raise CalypshomeApiError(f"Erreur reseau {method} : {err!r}") from err
        return None

    async def get_shutters(self) -> list[dict]:
        """Retourne la liste des volets {id, name, actions} en suivant la pagination."""
        items: list[dict] = []
        url: str | None = f"{BASE_URL}{OBJECTS_PATH}"
        seen: set[str] = set()

        while url and url not in seen:  # une pagination qui boucle ne doit rien dupliquer
            seen.add(url)
            data = await self._async_request("GET", url)
            if not isinstance(data, dict):
                raise CalypshomeApiError("Reponse inattendue du serveur")
            for entry in data.get("content") or []:
                res = entry.get("resource") or {}
                if res.get("typeName") == SHUTTER_TYPE and not (res.get("flags") or {}).get(
                    "hidden"
                ):
                    items.append({
                        "id": res.get("id"),
                        "name": res.get("name") or f"Volet {res.get('id')}",
                        "actions": [a.get("name") for a in res.get("actions") or []],
                    })
            url = self._next_page(url, data.get("next"))

        _LOGGER.debug("%d volets recuperes", len(items))
        return items

    @staticmethod
    def _next_page(current: str, link: Any) -> str | None:
        """Page suivante, sur le meme serveur : le token ne doit partir nulle part ailleurs."""
        if not link:
            return None
        target = URL(current).join(URL(str(link)))
        if target.host != URL(BASE_URL).host:
            _LOGGER.warning("Page suivante ignoree : elle pointe vers un autre serveur")
            return None
        return f"{BASE_URL}{target.raw_path_qs}"

    async def send_action(self, object_id: int | str, action: str) -> bool:
        """Envoie une action a un volet. Leve CalypshomeApiError en cas d'echec."""
        await self._async_request(
            "PUT", f"{BASE_URL}{OBJECTS_PATH}/{object_id}", {"actions": [{"name": action}]}
        )
        return True
