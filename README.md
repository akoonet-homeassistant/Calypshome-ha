# Calyps'HOME pour Home Assistant

[English](README.en.md) | **Français**

[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://github.com/hacs/integration)
[![Open your Home Assistant instance and open this repository inside HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=akoonet-homeassistant&repository=Calypshome-ha&category=integration)
[![GitHub release](https://img.shields.io/github/v/release/akoonet-homeassistant/Calypshome-ha?display_name=tag)](https://github.com/akoonet-homeassistant/Calypshome-ha/releases)
[![License](https://img.shields.io/github/license/akoonet-homeassistant/Calypshome-ha)](LICENSE)

Intégration personnalisée (custom component) permettant de piloter des **volets roulants Profalux Neosol 868** depuis Home Assistant, au choix :

- **en local**, avec la clé USB radio 868 MHz Neosol, branchée directement sur Home Assistant : ni internet, ni box, ni compte ;
- **par le cloud** Calyps'HOME / Avidsen, avec les identifiants de l'application mobile.

Dans les deux cas, les volets ne renvoient pas leur position réelle : l'intégration **l'estime par minuterie** (temps de course réglable par volet), ce qui permet d'exposer des entités `cover` avec position en pourcentage.

| | |
|---|---|
| **Domaine** | `calypshome` |
| **Classe IoT** | `assumed_state` |
| **Configuration** | Interface (config flow), aucun YAML requis |
| **Matériel visé** | Volets Profalux Neosol 868 |
| **Clé USB validée** | `MAI-DONGLE868-1A` (« Dongle Neosol ») |
| **Home Assistant** | 2025.2 ou plus récent |
| **Langues** | Français, Anglais |

---

## ⚠️ Avertissement

**Installation et utilisation à vos propres risques.** Ce projet est fourni « tel quel », sans aucune garantie de fonctionnement, de fiabilité ou d'adéquation à un usage particulier — y compris concernant le pilotage réel de vos volets. Aucune garantie n'est non plus assurée sur les modifications de code éventuellement apportées (par vous-même ou par des tiers).

Projet non affilié à Avidsen, Profalux ni Stella Advanced Technology. L'API cloud et le protocole de la clé USB sont non documentés par leurs fabricants et peuvent évoluer ou cesser de fonctionner sans préavis.

---

## Sommaire

- [Avertissement](#️-avertissement)
- [Local ou cloud ?](#local-ou-cloud-)
- [Fonctionnalités](#fonctionnalités)
- [Captures d'écran](#captures-décran)
- [Entités créées](#entités-créées)
- [Installation](#installation)
- [Configuration](#configuration)
- [Enregistrer les volets dans la clé](#enregistrer-les-volets-dans-la-clé)
- [Passer du cloud au local](#passer-du-cloud-au-local)
- [Fonctionnement de l'estimation de position](#fonctionnement-de-lestimation-de-position)
- [Structure du dépôt](#structure-du-dépôt)
- [Limitations connues](#limitations-connues)
- [Dépannage](#dépannage)
- [Contribuer](#contribuer)
- [Remerciements](#remerciements)
- [Licence](#licence)

---

## Local ou cloud ?

| | Local (clé USB) | Cloud |
|---|---|---|
| Fonctionne sans internet | Oui | Non |
| Box Calyps'HOME nécessaire | Non | Oui |
| Compte Calyps'HOME nécessaire | Non | Oui |
| Application mobile Calyps'HOME | Ne pilote plus les volets | Fonctionne |
| Télécommandes d'origine | Fonctionnent | Fonctionnent |
| Emplacement de la clé | Sur Home Assistant, à portée radio des volets | Sur la box |

Les appairages sont enregistrés dans la clé et dans les moteurs : les volets déjà associés à la box fonctionnent en local **sans nouvel appairage**. Avec une clé neuve, chaque volet s'ajoute avec sa télécommande d'origine : voir [Enregistrer les volets dans la clé](#enregistrer-les-volets-dans-la-clé). On peut revenir au cloud à tout moment en remettant la clé sur la box.

---

## Fonctionnalités

- **Pilotage local** par la clé USB Neosol 868 MHz, détectée automatiquement par Home Assistant.
- **Bascule cloud ↔ local** par « Reconfigurer », en conservant entités, automatisations et historiques.
- **Ajout d'un volet sans la box** : un assistant guide l'appairage avec la télécommande d'origine.
- **Assistant d'association** : chaque canal de la clé fait bouger son volet 2 secondes pour l'identifier.
- **Indicateur de mode** et **état de la clé USB**, utilisables dans vos automatisations.
- Entité `cover` par volet avec **Ouvrir / Fermer / Stop** et **positionnement précis** (0–100 %).
- Estimation de position par temps de course, avec envoi automatique d'un `STOP` à l'arrivée sur une position intermédiaire.
- **Bouton « position favorite »** pour rappeler la position mémorisée dans le moteur.
- **Réglages par volet** : temps de montée, temps de descente, pourcentage de la position favorite.
- Restauration de la dernière position estimée et des réglages après un redémarrage.
- Mode cloud : découverte automatique des volets, renouvellement du jeton et reconnexion guidée si le mot de passe change.
- Interface entièrement **traduite (français / anglais)**, noms d'entités inclus.

---

## Captures d'écran

Les noms et adresses affichés sont fictifs.

**L'intégration en mode local** : le titre et l'appareil principal indiquent le mode utilisé.

<p align="center">
  <img src="images/integration-devices.png" width="85%" alt="Page de l'intégration Calyps'HOME en mode local">
</p>

**L'appareil principal** : mode de pilotage, état de la clé USB et pause entre deux volets.

<p align="center">
  <img src="images/local-device.png" width="85%" alt="Appareil principal : clé USB connectée, mode local">
</p>

**Un volet** : commandes, position favorite et temps de course.

<p align="center">
  <img src="images/device-detail.png" width="85%" alt="Page d'un volet : commandes et réglages">
</p>

---

## Entités créées

Les noms sont **localisés selon la langue de Home Assistant** (exemples en français ci-dessous).

**Pour chaque volet**

| Entité | Type | Rôle |
|--------|------|------|
| `<volet>` | Cover | Pilotage ouverture / fermeture / stop / position |
| `<volet> Position favorite` | Button | Rappel de la position favorite du moteur |
| `<volet> Temps de montée` | Number (3–120 s) | Temps de course complet à la montée (estimation de position) |
| `<volet> Temps de descente` | Number (3–120 s) | Temps de course complet à la descente |
| `<volet> Position favorite (%)` | Number (0–100 %) | Pourcentage attribué à la position favorite pour recaler l'estimation |

En mode cloud, le bouton et le curseur « position favorite » ne sont créés que pour les volets exposant l'action `FAV_CALL_1`.

**Pour l'installation** (appareil « Calyps'HOME »)

| Entité | Type | Rôle |
|--------|------|------|
| `Mode de pilotage` | Sensor (diagnostic) | `local` ou `cloud` |
| `Clé USB` | Binary sensor (diagnostic) | Connectée ou non ; en mode local seulement |
| `Pause entre deux volets` | Number (0,5–10 s) | Temps entre deux ordres de la clé, 2 s par défaut ; en mode local seulement |

Exemple d'alerte si la clé ne répond plus (adaptez les identifiants d'entité) :

```yaml
alias: "Volets : clé USB déconnectée"
triggers:
  - trigger: state
    entity_id: binary_sensor.calyps_home_cle_usb
    to: "off"
    for: "00:02:00"
actions:
  - action: persistent_notification.create
    data:
      title: "Volets"
      message: "La clé USB Neosol ne répond plus : les volets ne sont plus pilotables."
mode: single
```

---

## Installation

### Via HACS (recommandé)

1. HACS → **Intégrations** → rechercher **Calyps'HOME**.
2. Installer, puis **redémarrer Home Assistant**.

[![Ouvrir dans HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=akoonet-homeassistant&repository=Calypshome-ha&category=integration)

Si l'intégration n'apparaît pas encore dans la recherche, ajoutez-la comme dépôt personnalisé :

1. HACS → menu ⋮ → **Dépôts personnalisés**.
2. Ajouter l'URL `https://github.com/akoonet-homeassistant/Calypshome-ha`, catégorie **Integration**.
3. Rechercher **Calyps'HOME**, installer, puis **redémarrer Home Assistant**.

### Installation manuelle

1. Copier le dossier `custom_components/calypshome` dans le répertoire `custom_components` de votre configuration Home Assistant.
2. Redémarrer Home Assistant.

---

## Configuration

Dans **Paramètres → Appareils et services → Ajouter une intégration**, recherchez **Calyps'HOME**, puis choisissez le mode.

> **Vous utilisez déjà l'intégration en cloud ?** N'ajoutez pas de nouvelle entrée, suivez [Passer du cloud au local](#passer-du-cloud-au-local).

### Mode local (clé USB)

1. Branchez la clé sur la machine qui héberge Home Assistant.
2. Choisissez **Clé USB 868 MHz (local)** et validez le port, détecté automatiquement.
3. Enregistrez vos volets, selon votre point de départ :

| Votre situation | Quoi faire |
|---|---|
| **La clé vient d'une box** déjà utilisée | [Cas 1 : reconnaître les volets](#cas-1--la-clé-vient-dune-box) |
| **La clé est neuve**, ou il manque un volet | [Cas 2 : ajouter un volet avec sa télécommande](#cas-2--clé-neuve-ou-nouveau-volet) |

#### Home Assistant en machine virtuelle

La clé doit être transmise à la machine virtuelle. Exemple avec Proxmox, sur le nœud où la clé est branchée :

```bash
qm set VMID -usb0 host=10c4:0003
qm shutdown VMID && qm start VMID
```

L'**arrêt complet** de la machine virtuelle est souvent nécessaire : redémarrer Home Assistant ne suffit pas. La machine virtuelle doit ensuite rester sur ce nœud.

### Mode cloud

Choisissez **Compte Calyps'HOME (cloud)** et saisissez l'**email** et le **mot de passe** de l'application mobile. Les volets sont créés automatiquement.

<p align="center">
  <img src="images/config-flow.png" width="45%" alt="Formulaire du compte Calyps'HOME">
</p>

Le champ **Identifiant d'appareil** est facultatif : il sert seulement si Avidsen refuse la connexion parce que trop d'appareils sont liés au compte.

### Réglage des temps de course

Le fonctionnement en position repose entièrement sur les **temps de course**. Pour chaque volet :

1. Mesurer au chronomètre le temps d'une **montée complète** et d'une **descente complète**.
2. Reporter ces valeurs dans les curseurs `Temps de montée` / `Temps de descente` du volet.

Plus la mesure est précise, plus l'estimation de position sera fiable. Le menu **Options** de l'intégration permet aussi de saisir en une fois les temps de tous les volets : ce sont les mêmes réglages que les curseurs.

### Position favorite

Le curseur `Position favorite (%)` indique à quel pourcentage correspond la position mémorisée dans le moteur. Lors d'un appui sur le bouton favori, le volet rejoint sa position matérielle et l'estimation Home Assistant est recalée sur cette valeur.

---

## Enregistrer les volets dans la clé

La clé possède 50 canaux. Chaque volet enregistré occupe un canal, et la clé ne connaît pas le nom des volets : c'est vous qui les nommez dans Home Assistant.

### Cas 1 : la clé vient d'une box

Vos volets sont déjà dans la clé, il suffit de les reconnaître.

1. Débranchez la clé de la box **sans supprimer les volets** dans l'application, et branchez-la sur Home Assistant.
2. Choisissez **Reconnaître les volets de la clé**.
3. Pour chaque canal, faites bouger le volet 2 secondes, donnez-lui son nom, puis enregistrez. Si rien ne bouge, choisissez **Ignorer ce canal**.
4. Choisissez **Terminer**, vérifiez le récapitulatif et validez.

<p align="center">
  <img src="images/local-setup.png" width="100%" alt="Reconnaître les volets : mode, port, identification d'un volet, récapitulatif">
</p>

### Cas 2 : clé neuve ou nouveau volet

La clé apprend un volet à la fois, grâce à **la télécommande d'origine de ce volet**. Il n'y a besoin ni de la box, ni de l'application, ni d'un compte.

**Il vous faut** : la télécommande qui pilote déjà le volet, et la clé à portée radio de celui-ci.

1. Avec la télécommande, arrêtez le volet **à mi-hauteur**.
2. Dans l'assistant, validez l'écran **Ajouter un volet (1/2)**. Vous avez alors **60 secondes**.
3. Sur la télécommande d'origine :
   1. **montée**, jusqu'en haut ;
   2. **descente**, environ 4 lattes ;
   3. **stop** ;
   4. **montée**, jusqu'en haut.
4. Attendez la fin de la minute sans utiliser d'autre volet, puis validez.
5. Essayez le volet. S'il bouge, donnez-lui un nom et enregistrez.
6. Choisissez **Ajouter un volet avec sa télécommande** pour le suivant, ou **Terminer**.

<p align="center">
  <img src="images/local-pairing.png" width="100%" alt="Ajouter un volet : préparation, séquence à la télécommande, essai, volet suivant">
</p>

**Bon à savoir**

- La télécommande d'origine **continue de fonctionner**. Seul le volet qu'elle commande est ajouté.
- **Le volet ne répond pas ?** Choisissez **Ignorer ce canal**, puis recommencez : le même canal est réutilisé.
- **Une télécommande qui pilote plusieurs volets** : la séquence doit être faite sur un seul volet à la fois.
- Certaines télécommandes ont un sélecteur `P`/`N` et une procédure différente, **non testée** avec cette intégration.
- **Pour ajouter un volet plus tard** : **⋮ → Reconfigurer → Clé USB**, puis **Ajouter un volet avec sa télécommande**. Les volets déjà enregistrés sont conservés.

Une fois les volets enregistrés, lancez une fermeture complète pour recaler leur position, puis [réglez les temps de course](#réglage-des-temps-de-course).

---

## Passer du cloud au local

1. Mettez l'intégration à jour et redémarrez Home Assistant.
2. Déplacez la clé de la box vers Home Assistant.
3. Sur l'entrée Calyps'HOME : menu **⋮ → Reconfigurer → Clé USB 868 MHz (local)**.
4. Choisissez **Reconnaître les volets de la clé**, et associez chaque canal au volet correspondant dans la liste.

Les entités gardent leurs identifiants : automatisations, groupes, tableaux de bord et historiques continuent de fonctionner. Cette bascule fonctionne même si le cloud Avidsen est injoignable.

**Pour revenir au cloud** : remettez la clé sur la box, puis **⋮ → Reconfigurer → Compte Calyps'HOME (cloud)**.

---

## Fonctionnement de l'estimation de position

Ni le cloud ni la clé USB ne donnent de retour de position : la liaison radio est à sens unique. À chaque commande, l'intégration :

1. envoie l'action (ouvrir, fermer, stop, position favorite) ;
2. démarre un minuteur qui interpole la position, chaque seconde, à partir du temps de course configuré ;
3. envoie un `STOP` automatique au moment calculé lorsque la cible est une position intermédiaire.

En conséquence, la position affichée est une **estimation**. Une désynchronisation peut survenir après une commande émise en dehors de Home Assistant (télécommande physique, application mobile) ou après une coupure moteur. Une ouverture ou fermeture complète permet de recaler l'estimation. C'est pourquoi les boutons **Ouvrir** et **Fermer** restent toujours actifs, même si Home Assistant croit le volet déjà ouvert ou fermé.

Si une commande ne peut pas être envoyée (clé débranchée, cloud injoignable), l'action se termine **en erreur** dans Home Assistant. Dans une automatisation qui doit continuer malgré tout, ajoutez `continue_on_error: true` à l'action.

---

## Structure du dépôt

```
Calypshome-ha/
├── custom_components/
│   └── calypshome/
│       ├── __init__.py
│       ├── api.py             (client cloud)
│       ├── local.py           (client clé USB)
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

## Limitations connues

- **Position estimée, non mesurée** : dépend de la justesse des temps de course et peut dériver si le volet est piloté par un autre moyen.
- **Aucune confirmation de mouvement** : une commande acceptée signifie qu'elle a été envoyée, pas que le volet a bougé.
- **Une seule référence de clé validée** : `MAI-DONGLE868-1A`. Les autres clés Neosol 868 fonctionnent peut-être, sans garantie.
- **Télécommande d'origine indispensable** pour ajouter un volet à la clé. La procédure vient de la documentation de `pyneosol`, où elle est validée ; avec cette intégration, elle n'a été testée qu'en simulation. Elle peut différer selon la télécommande.
- **Pas de suppression dans la clé** : retirer un volet de Home Assistant n'efface pas son appairage dans le moteur. L'appareil d'un volet qui n'est plus associé peut être supprimé depuis sa page.
- **Ordres espacés** (mode local, 2 secondes par défaut, réglable) : la clé émet un ordre à la fois. Une commande groupée fait donc partir les volets l'un après l'autre, puis chaque ordre est envoyé une seconde fois, au cas où un volet ne l'aurait pas reçu. Un « stop » passe en priorité. Si vous arrêtez un volet avec sa télécommande juste après une commande groupée, ce second envoi peut le faire repartir.
- **Portée radio** : en mode local, la clé doit être à portée des volets. Une rallonge USB aide à l'éloigner du métal et des autres clés radio.
- **Limite d'appareils Avidsen** (mode cloud) : un compte accepte un nombre restreint d'appareils. L'intégration utilise un identifiant stable, dérivé du login, pour ne pas en déclarer un nouveau à chaque démarrage.

---

## Dépannage

**Mode local**

- **« Aucune clé détectée »** : vérifier le branchement. En machine virtuelle, transmettre la clé puis arrêter complètement la machine avant de la relancer.
- **« Impossible de lire la clé »** : vérifier qu'aucun autre programme n'utilise ce port, et qu'il ne s'agit pas d'une clé Zigbee.
- **Volets indisponibles** : la clé ne répond plus. Ils reviennent seuls environ une minute après le rebranchement.
- **L'ajout d'un volet échoue** : vérifier que la télécommande pilote bien ce volet, partir de la mi-hauteur, faire toute la séquence en moins de 60 secondes, et rapprocher la clé.
- **Un volet ne réagit jamais, même commandé seul** : rapprocher la clé, ou utiliser une rallonge USB.
- **Un volet rate une commande groupée, mais réagit quand il est commandé seul** : augmenter `Pause entre deux volets` sur l'appareil principal, par pas de 0,5 seconde. Si tout fonctionne, vous pouvez aussi essayer de la réduire. Le changement est immédiat.

**Mode cloud**

- **« Identifiants invalides »** : vérifier email / mot de passe dans l'application mobile Calyps'HOME.
- **« Impossible de contacter le serveur »** : problème réseau ou indisponibilité du cloud Avidsen.
- **« Trop d'appareils sont liés à ce compte »** : supprimer un appareil inutilisé, contacter le support Avidsen, ou saisir un identifiant d'appareil déjà connu du compte.

**Dans les deux modes**

- **Position incohérente** : lancer une ouverture ou fermeture complète pour recaler l'estimation, et affiner les temps de course.

Pour des logs détaillés, ajouter dans `configuration.yaml` :

```yaml
logger:
  logs:
    custom_components.calypshome: debug
```

---

## Contribuer

Les issues et pull requests sont les bienvenues. Merci de décrire votre modèle de volet et le comportement observé (logs en niveau `debug` si possible).

---

## Remerciements

Le mode local repose sur [pyneosol](https://github.com/bbayszczak/pyneosol) de Benoit Bayszczak, qui a documenté le protocole de la clé Neosol.

---

## Licence

Distribué sous licence [MIT](LICENSE).
