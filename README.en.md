# Calyps'HOME for Home Assistant

**English** | [Français](README.md)

[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://github.com/hacs/integration)
[![Open your Home Assistant instance and open this repository inside HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=akoonet-homeassistant&repository=Calypshome-ha&category=integration)
[![GitHub release](https://img.shields.io/github/v/release/akoonet-homeassistant/Calypshome-ha?display_name=tag)](https://github.com/akoonet-homeassistant/Calypshome-ha/releases)
[![License](https://img.shields.io/github/license/akoonet-homeassistant/Calypshome-ha)](LICENSE)

Custom integration to control **Profalux Neosol 868 roller shutters** from Home Assistant, either:

- **locally**, with the Neosol 868 MHz radio USB dongle, plugged straight into Home Assistant: no internet, no box, no account;
- **through the cloud** (Calyps'HOME / Avidsen), with your mobile app credentials.

In both cases the shutters never report their real position: the integration **estimates it with a timer** (per-shutter travel time), which makes `cover` entities with a percentage position possible.

| | |
|---|---|
| **Domain** | `calypshome` |
| **IoT class** | `assumed_state` |
| **Configuration** | UI (config flow), no YAML required |
| **Target hardware** | Profalux Neosol 868 shutters |
| **Validated USB dongle** | `MAI-DONGLE868-1A` ("Dongle Neosol") |
| **Home Assistant** | 2025.2 or later |
| **Languages** | English, French |

---

## ⚠️ Disclaimer

**Install and use at your own risk.** This project is provided "as is", with no guarantee of proper operation, reliability, or fitness for any particular purpose — including actually controlling your shutters correctly. No guarantee is provided either regarding any code modifications that may be made (by the maintainer or by third parties).

Project not affiliated with Avidsen, Profalux or Stella Advanced Technology. Neither the cloud API nor the USB dongle protocol is documented by its manufacturer, and both may change or stop working without notice.

---

## Table of contents

- [Disclaimer](#️-disclaimer)
- [Local or cloud?](#local-or-cloud)
- [Features](#features)
- [Screenshots](#screenshots)
- [Entities created](#entities-created)
- [Installation](#installation)
- [Configuration](#configuration)
- [Registering shutters in the dongle](#registering-shutters-in-the-dongle)
- [Switching from cloud to local](#switching-from-cloud-to-local)
- [How position estimation works](#how-position-estimation-works)
- [Repository structure](#repository-structure)
- [Known limitations](#known-limitations)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [Acknowledgements](#acknowledgements)
- [License](#license)

---

## Local or cloud?

| | Local (USB dongle) | Cloud |
|---|---|---|
| Works without internet | Yes | No |
| Calyps'HOME box needed | No | Yes |
| Calyps'HOME account needed | No | Yes |
| Calyps'HOME mobile app | No longer controls the shutters | Works |
| Original remotes | Work | Work |
| Where the dongle goes | On Home Assistant, within radio range of the shutters | On the box |

Pairings are stored in the dongle and in the motors: shutters already linked to the box work locally **without pairing them again**. With a new dongle, each shutter is added with its original remote: see [Registering shutters in the dongle](#registering-shutters-in-the-dongle). You can go back to the cloud at any time by returning the dongle to the box.

---

## Features

- **Local control** with the Neosol 868 MHz USB dongle, detected automatically by Home Assistant.
- **Switch between cloud and local** from "Reconfigure", keeping entities, automations and history.
- **Add a shutter without the box**: an assistant guides you through pairing with the original remote.
- **Linking assistant**: each dongle channel moves its shutter for 2 seconds so you can identify it.
- **Control mode** and **USB dongle status** entities, usable in your automations.
- One `cover` entity per shutter with **Open / Close / Stop** and **precise positioning** (0–100%).
- Position estimation from travel time, with an automatic `STOP` when reaching an intermediate position.
- **"Favorite position" button** to recall the position stored in the motor.
- **Per-shutter settings**: up travel time, down travel time, favorite position percentage.
- Restores the last estimated position and settings after a restart.
- Cloud mode: automatic shutter discovery, token renewal and guided re-authentication if the password changes.
- Fully **translated interface (English / French)**, entity names included.

---

## Screenshots

All names and addresses shown are fictional.

**The integration in local mode**: the title and the main device show which mode is in use.

<p align="center">
  <img src="images/integration-devices-en.png" width="85%" alt="Calyps'HOME integration page in local mode">
</p>

**The main device**: control mode, USB dongle status and delay between shutters.

<p align="center">
  <img src="images/local-device-en.png" width="85%" alt="Main device: USB dongle connected, local mode">
</p>

**A shutter**: controls, favorite position and travel times.

<p align="center">
  <img src="images/device-detail-en.png" width="85%" alt="Shutter page: controls and settings">
</p>

---

## Entities created

Names are **localized to the Home Assistant language** (English examples below).

**For each shutter**

| Entity | Type | Purpose |
|--------|------|---------|
| `<shutter>` | Cover | Open / close / stop / position control |
| `<shutter> Favorite position` | Button | Recalls the motor's favorite position |
| `<shutter> Up travel time` | Number (3–120 s) | Full upward travel time (position estimation) |
| `<shutter> Down travel time` | Number (3–120 s) | Full downward travel time |
| `<shutter> Favorite position (%)` | Number (0–100%) | Percentage assigned to the favorite position to re-sync the estimate |

In cloud mode, the "favorite position" button and slider are only created for shutters exposing the `FAV_CALL_1` action.

**For the installation** ("Calyps'HOME" device)

| Entity | Type | Purpose |
|--------|------|---------|
| `Control mode` | Sensor (diagnostic) | `local` or `cloud` |
| `USB dongle` | Binary sensor (diagnostic) | Connected or not; local mode only |
| `Delay between shutters` | Number (0.5–10 s) | Time between two dongle commands, 2 s by default; local mode only |

Example alert when the dongle stops responding (adapt the entity IDs):

```yaml
alias: "Shutters: USB dongle disconnected"
triggers:
  - trigger: state
    entity_id: binary_sensor.calyps_home_usb_dongle
    to: "off"
    for: "00:02:00"
actions:
  - action: persistent_notification.create
    data:
      title: "Shutters"
      message: "The Neosol USB dongle is not responding: the shutters cannot be controlled."
mode: single
```

---

## Installation

### Via HACS (recommended)

1. HACS → **Integrations** → search for **Calyps'HOME**.
2. Install, then **restart Home Assistant**.

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=akoonet-homeassistant&repository=Calypshome-ha&category=integration)

If the integration does not show up in the search yet, add it as a custom repository:

1. HACS → ⋮ menu → **Custom repositories**.
2. Add the URL `https://github.com/akoonet-homeassistant/Calypshome-ha`, category **Integration**.
3. Search for **Calyps'HOME**, install, then **restart Home Assistant**.

### Manual installation

1. Copy the `custom_components/calypshome` folder into the `custom_components` directory of your Home Assistant configuration.
2. Restart Home Assistant.

---

## Configuration

In **Settings → Devices & services → Add integration**, search for **Calyps'HOME**, then choose the mode.

> **Already using the integration with the cloud?** Do not add a new entry, follow [Switching from cloud to local](#switching-from-cloud-to-local).

### Local mode (USB dongle)

1. Plug the dongle into the machine running Home Assistant.
2. Choose **868 MHz USB dongle (local)** and confirm the port, detected automatically.
3. Register your shutters, depending on where you start from:

| Your situation | What to do |
|---|---|
| **The dongle comes from a box** already in use | [Case 1: identify the shutters](#case-1-the-dongle-comes-from-a-box) |
| **The dongle is new**, or a shutter is missing | [Case 2: add a shutter with its remote](#case-2-new-dongle-or-new-shutter) |

#### Home Assistant in a virtual machine

The dongle must be passed through to the virtual machine. Example with Proxmox, on the node the dongle is plugged into:

```bash
qm set VMID -usb0 host=10c4:0003
qm shutdown VMID && qm start VMID
```

A **full shutdown** of the virtual machine is often required: restarting Home Assistant is not enough. The virtual machine must then stay on that node.

### Cloud mode

Choose **Calyps'HOME account (cloud)** and enter the **email** and **password** used in the mobile app. Shutters are created automatically.

<p align="center">
  <img src="images/config-flow-en.png" width="45%" alt="Calyps'HOME account form">
</p>

The **Device ID** field is optional: it is only needed if Avidsen refuses the sign-in because too many devices are linked to the account.

### Setting travel times

Positioning relies entirely on **travel times**. For each shutter:

1. Time a **full opening** and a **full closing** with a stopwatch.
2. Enter these values in the shutter's `Up travel time` / `Down travel time` sliders.

The more accurate the measurement, the more reliable the position estimate. The integration's **Options** menu can also set the times of all shutters at once: these are the same settings as the sliders.

### Favorite position

The `Favorite position (%)` slider indicates the percentage matching the position stored in the motor. When the favorite button is pressed, the shutter goes to its hardware position and the Home Assistant estimate is re-synced to that value.

---

## Registering shutters in the dongle

The dongle has 50 channels. Each registered shutter uses one channel, and the dongle does not know shutter names: you name them in Home Assistant.

### Case 1: the dongle comes from a box

Your shutters are already in the dongle, you only need to identify them.

1. Unplug the dongle from the box **without deleting the shutters** in the app, and plug it into Home Assistant.
2. Choose **Identify the shutters in the dongle**.
3. For each channel, move the shutter for 2 seconds, name it, then save. If nothing moves, choose **Skip this channel**.
4. Choose **Finish**, check the summary and submit.

<p align="center">
  <img src="images/local-setup-en.png" width="100%" alt="Identifying shutters: mode, port, identifying a shutter, summary">
</p>

### Case 2: new dongle or new shutter

The dongle learns one shutter at a time, using **that shutter's original remote**. No box, app or account is needed.

**You need**: the remote that already controls the shutter, and the dongle within radio range of it.

1. With the remote, stop the shutter **halfway**.
2. In the assistant, submit the **Add a shutter (1/2)** screen. You then have **60 seconds**.
3. On the original remote:
   1. **up**, all the way;
   2. **down**, about 4 slats;
   3. **stop**;
   4. **up**, all the way.
4. Wait for the minute to end without using any other shutter, then submit.
5. Test the shutter. If it moves, name it and save.
6. Choose **Add a shutter with its remote** for the next one, or **Finish**.

<p align="center">
  <img src="images/local-pairing-en.png" width="100%" alt="Adding a shutter: preparation, remote sequence, test, next shutter">
</p>

**Good to know**

- The original remote **keeps working**. Only the shutter it controls is added.
- **The shutter does not respond?** Choose **Skip this channel**, then try again: the same channel is reused.
- **A remote that controls several shutters**: the sequence must be done on one shutter at a time.
- Some remotes have a `P`/`N` switch and a different procedure, **not tested** with this integration.
- **To add a shutter later**: **⋮ → Reconfigure → USB dongle**, then **Add a shutter with its remote**. Shutters already registered are kept.

Once the shutters are registered, close them fully once to re-sync their position, then [set the travel times](#setting-travel-times).

---

## Switching from cloud to local

1. Update the integration and restart Home Assistant.
2. Move the dongle from the box to Home Assistant.
3. On the Calyps'HOME entry: **⋮ menu → Reconfigure → 868 MHz USB dongle (local)**.
4. Choose **Identify the shutters in the dongle**, and link each channel to the matching shutter in the list.

Entities keep their IDs: automations, groups, dashboards and history keep working. The switch works even when the Avidsen cloud is unreachable.

**To go back to the cloud**: return the dongle to the box, then **⋮ → Reconfigure → Calyps'HOME account (cloud)**.

---

## How position estimation works

Neither the cloud nor the USB dongle reports a position: the radio link is one-way. For each command, the integration:

1. sends the action (open, close, stop, favorite position);
2. starts a timer that interpolates the position, every second, from the configured travel time;
3. sends an automatic `STOP` at the calculated time when the target is an intermediate position.

The displayed position is therefore an **estimate**. It can drift after a command issued outside Home Assistant (physical remote, mobile app) or after a motor power cut. A full open or close re-syncs it. This is why the **Open** and **Close** buttons always stay active, even when Home Assistant believes the shutter is already open or closed.

If a command cannot be sent (dongle unplugged, cloud unreachable), the action ends **with an error** in Home Assistant. In an automation that must carry on regardless, add `continue_on_error: true` to the action.

---

## Repository structure

```
Calypshome-ha/
├── custom_components/
│   └── calypshome/
│       ├── __init__.py
│       ├── api.py             (cloud client)
│       ├── local.py           (USB dongle client)
│       ├── entity.py
│       ├── binary_sensor.py
│       ├── button.py
│       ├── config_flow.py
│       ├── const.py
│       ├── cover.py
│       ├── number.py
│       ├── sensor.py
│       ├── icons.json
│       ├── manifest.json
│       ├── strings.json
│       ├── brand/
│       └── translations/      (en, fr)
├── .github/workflows/         (hacs, hassfest, release)
├── images/
├── hacs.json
├── LICENSE
├── README.md                  (français)
└── README.en.md               (English)
```

---

## Known limitations

- **Estimated, not measured position**: depends on the accuracy of travel times and can drift if the shutter is operated by other means.
- **No movement confirmation**: an accepted command means it was sent, not that the shutter moved.
- **Only one dongle reference validated**: `MAI-DONGLE868-1A`. Other Neosol 868 dongles may work, without guarantee.
- **The original remote is required** to add a shutter to the dongle. The procedure comes from the `pyneosol` documentation, where it is validated; with this integration, it has only been tested in simulation. It may differ depending on the remote.
- **No removal from the dongle**: removing a shutter from Home Assistant does not erase its pairing in the motor. The device of a shutter that is no longer assigned can be deleted from its page.
- **Commands spaced out** (local mode, 2 seconds by default, adjustable): the dongle transmits one command at a time. A group command therefore starts the shutters one after another, then every command is sent a second time in case a shutter missed it. A "stop" takes priority. If you stop a shutter with its remote right after a group command, this second transmission may start it again.
- **Radio range**: in local mode, the dongle must be within range of the shutters. A USB extension cable helps keep it away from metal and other radio dongles.
- **Avidsen device limit** (cloud mode): an account accepts a limited number of devices. The integration uses a stable ID derived from the login, so it does not register a new device at each start.

---

## Troubleshooting

**Local mode**

- **"No dongle detected"**: check the connection. In a virtual machine, pass the dongle through, then shut the machine down completely and start it again.
- **"Cannot read the dongle"**: check that no other program is using the port, and that it is not a Zigbee dongle.
- **Shutters unavailable**: the dongle stopped responding. They come back on their own about a minute after it is plugged in again.
- **Adding a shutter fails**: check that the remote controls that shutter, start from halfway, complete the whole sequence within 60 seconds, and move the dongle closer.
- **A shutter never reacts, even on its own**: move the dongle closer, or use a USB extension cable.
- **A shutter misses a group command but reacts on its own**: increase `Delay between shutters` on the main device, in 0.5-second steps. If everything works, you can also try lowering it. The change is immediate.

**Cloud mode**

- **"Invalid credentials"**: check email / password in the Calyps'HOME mobile app.
- **"Cannot reach the server"**: network issue or Avidsen cloud unavailability.
- **"Too many devices are linked to this account"**: remove an unused device, contact Avidsen support, or enter a device ID the account already knows.

**Both modes**

- **Inconsistent position**: run a full open or close to re-sync the estimate, and fine-tune the travel times.

For detailed logs, add to `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.calypshome: debug
```

---

## Contributing

Issues and pull requests are welcome. Please describe your shutter model and the observed behavior (`debug`-level logs if possible).

---

## Acknowledgements

Local mode is built on [pyneosol](https://github.com/bbayszczak/pyneosol) by Benoit Bayszczak, who documented the Neosol dongle protocol.

---

## License

Distributed under the [MIT](LICENSE) license.
