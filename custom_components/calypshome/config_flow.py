"""Config flow pour Calyps'HOME."""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Mapping
from typing import Any

from pyneosol import Action, Dongle, NeosolError, NotADongleError
import voluptuous as vol

from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.usb import UsbServiceInfo

from .api import (
    CalypshomeApi,
    CalypshomeApiError,
    CalypshomeAuthError,
    CalypshomeDeviceLimitError,
)
from .const import (
    CONF_DEVICE_ID,
    CONF_LOGIN,
    CONF_MODE,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SHUTTERS,
    CONF_TRAVEL_TIMES,
    DEFAULT_TRAVEL_TIME,
    DOMAIN,
    LOCAL_TITLE,
    MODE_CLOUD,
    MODE_LOCAL,
)
from .local import (
    CalypshomeLocalApi,
    async_detected_ports,
    async_open_dongle,
    async_stable_path,
    dongle_uid,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_LOGIN): TextSelector(
            TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="username")
        ),
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(
                type=TextSelectorType.PASSWORD, autocomplete="current-password"
            )
        ),
        vol.Optional(CONF_DEVICE_ID): TextSelector(),
    }
)

CONF_ACTION = "action"
CONF_SHUTTER = "shutter"
CONF_ENTRY = "entry"

ACTION_UP = "test_up"
ACTION_DOWN = "test_down"
ACTION_SAVE = "save"
ACTION_SKIP = "skip"

# Duree du mouvement d'essai : assez pour reconnaitre le volet, sans course complete.
TEST_DURATION = 2.0

# Le moteur ecoute sa telecommande environ 60 s apres la trame d'appairage. Rien ne doit
# etre emis pendant ce temps : on garde une marge.
PAIRING_WINDOW = 65.0


def _is_local(entry: ConfigEntry) -> bool:
    return entry.data.get(CONF_MODE, MODE_CLOUD) == MODE_LOCAL


class CalypshomeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Gere l'ajout, la reconfiguration et la reauthentification."""

    VERSION = 1

    def __init__(self) -> None:
        self._entry: ConfigEntry | None = None  # entree a basculer ou a modifier
        self._port: str | None = None
        self._dongle: Dongle | None = None
        self._dongle_owned = False  # False : cle pretee par l'integration en cours
        self._uid = ""
        self._pending: list[int] = []  # canaux restant a identifier
        self._total = 0
        self._known: dict[int | str, str] = {}  # volets existants : id -> nom
        self._previous: dict[int, int | str] = {}  # canal -> id, association precedente
        self._assigned: list[dict[str, Any]] = []
        self._used: list[int] = []  # canaux ayant deja emis
        self._free: list[int] = []  # canaux jamais utilises
        self._pair_channel: int | None = None  # canal en cours d'appairage
        self._pair_deadline = 0.0

    @callback
    def async_remove(self) -> None:
        """Libere la cle si l'utilisateur ferme la fenetre en cours de route."""
        if self._dongle is not None:
            self.hass.async_create_task(self._release_dongle())

    # ----- choix du mode -----

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Cloud ou cle USB."""
        return self.async_show_menu(step_id="user", menu_options=["local", "cloud"])

    async def async_step_usb(self, discovery_info: UsbServiceInfo) -> ConfigFlowResult:
        """Cle detectee automatiquement par Home Assistant."""
        port = await async_stable_path(self.hass, discovery_info.device)
        await self.async_set_unique_id(f"usb_{discovery_info.serial_number or port}")
        self._abort_if_unique_id_configured()
        for entry in self._async_current_entries(include_ignore=False):
            if (
                _is_local(entry)
                and await async_stable_path(self.hass, entry.data[CONF_PORT]) == port
            ):
                return self.async_abort(reason="already_configured")
        self._port = port
        return await self.async_step_local()

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Passer en local, revenir au cloud ou refaire l'association."""
        self._entry = self._get_reconfigure_entry()
        if CONF_LOGIN not in self._entry.data:
            return await self.async_step_local_port()
        return self.async_show_menu(
            step_id="reconfigure", menu_options=["local_port", "reconfigure_cloud"]
        )

    # ----- mode cloud -----

    async def _async_try_login(self, user_input: dict[str, Any]) -> str | None:
        """Teste les identifiants ; renvoie la cle d'erreur ou None."""
        # un champ vide est absent de la saisie : on le garde pour effacer l'ancien
        user_input[CONF_DEVICE_ID] = (user_input.get(CONF_DEVICE_ID) or "").strip()
        api = CalypshomeApi(
            async_get_clientsession(self.hass),
            user_input[CONF_LOGIN],
            user_input[CONF_PASSWORD],
            user_input[CONF_DEVICE_ID],
        )
        try:
            await api.authenticate()
        except CalypshomeDeviceLimitError:
            return "too_many_devices"
        except CalypshomeAuthError:
            return "invalid_auth"
        except CalypshomeApiError:
            return "cannot_connect"
        return None

    async def async_step_cloud(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Compte Calyps'HOME."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if error := await self._async_try_login(user_input):
                errors["base"] = error
            else:
                await self.async_set_unique_id(user_input[CONF_LOGIN].lower())
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=user_input[CONF_LOGIN],
                    data={CONF_MODE: MODE_CLOUD, **user_input},
                )
        return self.async_show_form(
            step_id="cloud",
            data_schema=self._cloud_schema(user_input or {}),
            errors=errors,
        )

    def _cloud_schema(self, values: Mapping[str, Any]) -> vol.Schema:
        """Formulaire du compte, prerempli sauf le mot de passe."""
        return self.add_suggested_values_to_schema(
            STEP_USER_SCHEMA,
            {key: values.get(key) for key in (CONF_LOGIN, CONF_DEVICE_ID)},
        )

    async def async_step_reconfigure_cloud(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Revient au cloud, ou change les identifiants."""
        assert self._entry is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            if error := await self._async_try_login(user_input):
                errors["base"] = error
            else:
                await self.async_set_unique_id(user_input[CONF_LOGIN].lower())
                self._abort_if_unique_id_mismatch(reason="account_mismatch")
                return self._async_update_entry({CONF_MODE: MODE_CLOUD, **user_input})
        return self.async_show_form(
            step_id="reconfigure_cloud",
            data_schema=self._cloud_schema(user_input or self._entry.data),
            errors=errors,
        )

    # ----- mode local -----

    async def async_step_local(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Propose de basculer un compte cloud existant plutot que de creer des doublons."""
        if any(
            not _is_local(entry)
            for entry in self._async_current_entries(include_ignore=False)
        ):
            return self.async_show_menu(
                step_id="local", menu_options=["migrate", "local_port"]
            )
        return await self.async_step_local_port()

    async def async_step_migrate(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choisit le compte a basculer (automatique s'il est seul)."""
        entries = {
            entry.entry_id: entry
            for entry in self._async_current_entries(include_ignore=False)
            if not _is_local(entry)
        }
        if len(entries) == 1:
            self._entry = next(iter(entries.values()))
        elif user_input is not None:
            self._entry = entries.get(user_input[CONF_ENTRY])
        if self._entry is not None:
            return await self.async_step_local_port()
        return self.async_show_form(
            step_id="migrate",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ENTRY): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=eid, label=entry.title)
                                for eid, entry in entries.items()
                            ]
                        )
                    )
                }
            ),
        )

    async def async_step_local_port(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choix du port, puis lecture de la cle (aucune trame radio emise)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._port = user_input[CONF_PORT].strip()
            try:
                await self._open_dongle()
                assert self._dongle is not None
                info = await self._dongle.info()
                channels = await self._dongle.channels()
            except NotADongleError:
                errors["base"] = "not_a_dongle"
            except NeosolError as err:
                _LOGGER.debug("Ouverture de la cle impossible : %s", err)
                errors["base"] = "cannot_open"
            else:
                self._uid = dongle_uid(info.serial_number)
                if self._entry is None:
                    await self.async_set_unique_id(self._uid, raise_on_progress=False)
                    self._abort_if_unique_id_configured()
                self._used = [c.index for c in channels if c.is_used]
                self._free = [c.index for c in channels if not c.is_used]
                self._load_known()
                return await self.async_step_shutters()
            await self._release_dongle()

        ports = await async_detected_ports(self.hass)
        suggested = (
            self._port
            or (self._entry.data.get(CONF_PORT) if self._entry else None)
            or (ports[0] if ports else None)
        )
        if user_input is None and not ports:
            errors["base"] = "no_dongle"
        return self.async_show_form(
            step_id="local_port",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_PORT): SelectSelector(
                            SelectSelectorConfig(
                                options=ports,
                                custom_value=True,
                                mode=SelectSelectorMode.DROPDOWN,
                            )
                        )
                    }
                ),
                {CONF_PORT: suggested},
            ),
            errors=errors,
        )

    async def async_step_shutters(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Reconnaitre les volets deja dans la cle, ou en appairer un."""
        if not self._used:
            return await self.async_step_pair()
        return self.async_show_menu(
            step_id="shutters",
            menu_options=["identify", "pair"],
            description_placeholders={"count": str(len(self._used))},
        )

    async def async_step_identify(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Passe en revue tous les canaux deja utilises."""
        self._assigned = []
        self._pending = list(self._used)
        self._total = len(self._pending)
        return await self.async_step_channel()

    # ----- appairage d'un volet, avec sa telecommande d'origine -----

    async def async_step_pair(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Explique la preparation, puis ouvre la fenetre d'appairage."""
        errors: dict[str, str] = {}
        if user_input is not None:
            # un canal dont l'appairage a echoue est repris plutot que d'en user un autre
            channel = self._pair_channel
            if channel is None and self._free:
                channel = self._free.pop(0)
            if channel is None:
                errors["base"] = "no_free_channel"
            else:
                self._pair_channel = channel
                try:
                    await self._open_dongle()
                    assert self._dongle is not None
                    await self._dongle.register(channel)
                except NeosolError as err:
                    _LOGGER.warning("Appairage du canal %s impossible : %s", channel, err)
                    await self._release_dongle()
                    errors["base"] = "test_failed"
                else:
                    self._pair_deadline = time.monotonic() + PAIRING_WINDOW
                    return await self.async_step_pair_remote()
        return self.async_show_form(
            step_id="pair", data_schema=vol.Schema({}), errors=errors, last_step=False
        )

    async def async_step_pair_remote(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sequence a faire a la telecommande ; attend la fin de la fenetre."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if time.monotonic() >= self._pair_deadline:
                assert self._pair_channel is not None
                self._pending = [self._pair_channel]
                self._total = 1
                return await self.async_step_channel()
            errors["base"] = "pair_wait"
        return self.async_show_form(
            step_id="pair_remote",
            data_schema=vol.Schema({}),
            errors=errors,
            last_step=False,
        )

    async def async_step_more(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Appairer un autre volet, ou terminer."""
        return self.async_show_menu(
            step_id="more",
            menu_options=["pair", "finish"],
            description_placeholders={
                "count": str(len(self._assigned)),
                "list": self._assigned_list(),
            },
        )

    async def async_step_finish(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Va au recapitulatif, s'il y a quelque chose a enregistrer."""
        if not self._assigned:
            await self._release_dongle()
            return self.async_abort(reason="no_shutter")
        return await self.async_step_summary()

    def _assigned_list(self) -> str:
        """Volets associes et leur canal, en liste."""
        return "\n".join(f"- **{s['name']}** : {s['channel']}" for s in self._assigned)

    def _load_known(self) -> None:
        """Charge les volets deja connus et l'association en place."""
        self._known = {}
        self._previous = {}
        if self._entry is None:
            return
        # Le registre des appareils suffit : pas besoin que le cloud reponde.
        prefix = f"{self._entry.entry_id}_"
        for device in dr.async_entries_for_config_entry(
            dr.async_get(self.hass), self._entry.entry_id
        ):
            for domain, ident in device.identifiers:
                if domain == DOMAIN and ident.startswith(prefix):
                    raw = ident.removeprefix(prefix)
                    self._known[int(raw) if raw.isdigit() else raw] = (
                        device.name_by_user or device.name or raw
                    )
        self._previous = {
            s["channel"]: s["id"] for s in self._entry.data.get(CONF_SHUTTERS, [])
        }
        if _is_local(self._entry):
            # conserves si l'on ajoute seulement un volet par appairage
            self._assigned = [dict(s) for s in self._entry.data[CONF_SHUTTERS]]

    async def async_step_channel(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Identifie un canal : on fait bouger le volet, puis on le nomme."""
        errors: dict[str, str] = {}
        channel = self._pending[0]

        if user_input is not None:
            action = user_input[CONF_ACTION]
            name = (user_input.get(CONF_SHUTTER) or "").strip()
            if action in (ACTION_UP, ACTION_DOWN):
                if not await self._async_test_move(channel, action):
                    errors["base"] = "test_failed"
            elif action == ACTION_SKIP:
                self._pending.pop(0)
                self._assigned = [s for s in self._assigned if s["channel"] != channel]
            elif not name:
                errors[CONF_SHUTTER] = "name_required"
            elif not self._assign(channel, name):
                errors[CONF_SHUTTER] = "name_used"
            else:
                self._pending.pop(0)
                if channel == self._pair_channel:
                    self._pair_channel = None

            if not self._pending:
                return await self.async_step_more()
            if self._pending[0] != channel:
                channel = self._pending[0]
                user_input = None

        used = {s["id"] for s in self._assigned}
        free = {i: label for i, label in self._labels().items() if i not in used}
        suggested = dict(user_input or {})
        if user_input is None and self._previous.get(channel) in free:
            suggested[CONF_SHUTTER] = free[self._previous[channel]]

        shutter: SelectSelector | TextSelector = (
            SelectSelector(
                SelectSelectorConfig(
                    options=sorted(free.values(), key=str.casefold),
                    custom_value=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            )
            if self._known
            else TextSelector()
        )
        return self.async_show_form(
            step_id="channel",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(
                            CONF_ACTION,
                            # apres un appairage, le volet est en butee haute
                            default=ACTION_DOWN
                            if channel == self._pair_channel
                            else ACTION_UP,
                        ): SelectSelector(
                            SelectSelectorConfig(
                                options=[ACTION_UP, ACTION_DOWN, ACTION_SAVE, ACTION_SKIP],
                                mode=SelectSelectorMode.LIST,
                                translation_key="channel_action",
                            )
                        ),
                        vol.Optional(CONF_SHUTTER): shutter,
                    }
                ),
                suggested,
            ),
            description_placeholders={
                "channel": str(channel),
                "index": str(self._total - len(self._pending) + 1),
                "total": str(self._total),
            },
            errors=errors,
            last_step=False,
        )

    def _labels(self) -> dict[int | str, str]:
        """Libelles proposes : le nom, complete par l'id si deux volets sont homonymes."""
        names = [name.casefold() for name in self._known.values()]
        return {
            i: f"{name} ({i})" if names.count(name.casefold()) > 1 else name
            for i, name in self._known.items()
        }

    def _assign(self, channel: int, value: str) -> bool:
        """Associe au canal un volet connu, ou un nouveau volet du nom saisi."""
        by_label = {label.casefold(): i for i, label in self._labels().items()}
        shutter_id = by_label.get(value.casefold())
        name = self._known[shutter_id] if shutter_id is not None else value
        if shutter_id is None:
            shutter_id = f"{self._uid}_{channel}"
            if any(s["name"].casefold() == name.casefold() for s in self._assigned):
                return False
        if any(s["id"] == shutter_id for s in self._assigned):
            return False
        self._assigned.append({"id": shutter_id, "name": name, "channel": channel})
        return True

    async def _async_test_move(self, channel: int, action: str) -> bool:
        """Bref mouvement, toujours suivi d'un STOP."""
        move = Action.OPEN if action == ACTION_UP else Action.CLOSE
        try:
            await self._open_dongle()
            assert self._dongle is not None
            try:
                await self._dongle.send(channel, move)
                await asyncio.sleep(TEST_DURATION)
            finally:
                await self._dongle.stop(channel)
        except NeosolError as err:
            _LOGGER.warning("Essai du canal %s impossible : %s", channel, err)
            await self._release_dongle()
            return False
        return True

    async def async_step_summary(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Recapitulatif avant enregistrement."""
        if user_input is None:
            used = {s["id"] for s in self._assigned}
            missing = [n for i, n in self._known.items() if i not in used]
            return self.async_show_form(
                step_id="summary_missing" if missing else "summary",
                description_placeholders={
                    "count": str(len(self._assigned)),
                    "list": self._assigned_list(),
                    "missing": "\n".join(f"- {name}" for name in sorted(missing)),
                },
                last_step=True,
            )

        await self._release_dongle()
        data = {
            CONF_MODE: MODE_LOCAL,
            CONF_PORT: self._port,
            CONF_SHUTTERS: self._assigned,
        }
        if self._entry is not None:
            return self._async_update_entry(data)
        return self.async_create_entry(title=LOCAL_TITLE, data=data)

    async def async_step_summary_missing(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Meme recapitulatif, avec des volets non associes."""
        return await self.async_step_summary(user_input)

    # ----- outils -----

    @callback
    def _async_update_entry(self, updates: dict[str, Any]) -> ConfigFlowResult:
        """Met a jour l'entree ; son ecouteur de mise a jour la recharge."""
        assert self._entry is not None
        self.hass.config_entries.async_update_entry(
            self._entry, data={**self._entry.data, **updates}
        )
        if not self._entry.update_listeners:
            # entree en echec (cloud injoignable, cle absente) : pas d'ecouteur actif
            self.hass.config_entries.async_schedule_reload(self._entry.entry_id)
        return self.async_abort(
            reason="reconfigure_successful"
            if self.source == SOURCE_RECONFIGURE
            else "migrate_successful"
        )

    async def _open_dongle(self) -> None:
        """Ouvre la cle, ou emprunte celle que l'integration utilise deja."""
        if self._dongle is not None:
            return
        assert self._port is not None
        for entry in self._async_current_entries(include_ignore=False):
            api = self.hass.data.get(DOMAIN, {}).get(entry.entry_id)
            if (
                isinstance(api, CalypshomeLocalApi)
                and api.dongle is not None
                and await async_stable_path(self.hass, entry.data[CONF_PORT])
                == await async_stable_path(self.hass, self._port)
            ):
                self._dongle, self._dongle_owned = api.dongle, False
                return
        self._dongle, self._dongle_owned = await async_open_dongle(self._port), True

    async def _release_dongle(self) -> None:
        dongle, self._dongle = self._dongle, None
        if dongle is not None and self._dongle_owned:
            await dongle.close()

    # ----- reauthentification -----

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Demarre la reauthentification (mot de passe change, jeton refuse...)."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Demande les nouveaux identifiants et met a jour l'entree existante."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            if error := await self._async_try_login(user_input):
                errors["base"] = error
            else:
                new_unique_id = user_input[CONF_LOGIN].lower()
                # Le login a pu changer : on refuse s'il correspond deja a un
                # autre compte configure.
                for other in self._async_current_entries(include_ignore=False):
                    if (
                        other.entry_id != entry.entry_id
                        and other.unique_id == new_unique_id
                    ):
                        return self.async_abort(reason="already_configured")
                self.hass.config_entries.async_update_entry(
                    entry,
                    unique_id=new_unique_id,
                    title=user_input[CONF_LOGIN],
                    data={**entry.data, **user_input},
                )
                if not entry.update_listeners:
                    self.hass.config_entries.async_schedule_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self._cloud_schema(user_input or entry.data),
            description_placeholders={"login": entry.data[CONF_LOGIN]},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return CalypshomeOptionsFlow()


class CalypshomeOptionsFlow(OptionsFlow):
    """Permet de regler le temps de course par volet."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Affiche un champ temps d'ouverture ET de fermeture par volet."""
        api: CalypshomeApi = self.hass.data[DOMAIN][self.config_entry.entry_id]

        if user_input is not None:
            # user_input contient open_<id> et close_<id> -> on reconstruit le dict
            travel: dict[str, dict[str, int]] = {}
            for key, val in user_input.items():
                if key.startswith("open_"):
                    sid = key.replace("open_", "")
                    travel.setdefault(sid, {})["open"] = val
                elif key.startswith("close_"):
                    sid = key.replace("close_", "")
                    travel.setdefault(sid, {})["close"] = val
            return self.async_create_entry(
                title="", data={CONF_TRAVEL_TIMES: travel}
            )

        try:
            shutters = await api.get_shutters()
        except CalypshomeApiError:
            shutters = []

        current = self.config_entry.options.get(CONF_TRAVEL_TIMES, {})
        schema_dict = {}
        for s in shutters:
            sid = str(s["id"])
            cur = current.get(sid, {})
            open_def = cur.get("open", DEFAULT_TRAVEL_TIME)
            close_def = cur.get("close", DEFAULT_TRAVEL_TIME)
            name = s["name"]
            # Deux champs distincts, prefixes par le nom du volet pour s'y retrouver
            schema_dict[
                vol.Optional(
                    f"open_{sid}",
                    default=open_def,
                    description={"suggested_value": open_def},
                )
            ] = vol.All(vol.Coerce(int), vol.Range(min=3, max=120))
            schema_dict[
                vol.Optional(
                    f"close_{sid}",
                    default=close_def,
                    description={"suggested_value": close_def},
                )
            ] = vol.All(vol.Coerce(int), vol.Range(min=3, max=120))

        # liste lisible ID -> nom pour aider l'utilisateur a remplir les champs
        legende = "\n".join(f"- {s['name']} = id {s['id']}" for s in shutters)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(schema_dict),
            description_placeholders={
                "count": str(len(shutters)),
                "legende": legende,
            },
        )
