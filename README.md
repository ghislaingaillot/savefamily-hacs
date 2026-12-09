[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz/)
![GitHub Release](https://img.shields.io/github/v/release/ghislaingaillot/savefamily-hacs?include_prereleases)
![GitHub Downloads (all assets, latest release)](https://img.shields.io/github/downloads/ghislaingaillot/savefamily-hacs/latest/total)

[![HACS Action](https://github.com/ghislaingaillot/savefamily-hacs/actions/workflows/validate.yaml/badge.svg)](https://github.com/ghislaingaillot/savefamily-hacs/actions/workflows/validate.yaml)
[![Hassfest](https://github.com/ghislaingaillot/savefamily-hacs/actions/workflows/hassfest.yaml/badge.svg)](https://github.com/ghislaingaillot/savefamily-hacs/actions/workflows/hassfest.yaml)

# SaveFamily — Home Assistant Integration

*[Français ci-dessous](#savefamily--intégration-home-assistant)*

Unofficial Home Assistant integration for **SaveFamily** GPS smartwatches for kids.

This integration exposes the GPS position, battery level, step counter and connection status of each watch in Home Assistant, along with the watch alarms (SOS, low battery, safe zones, removal, fall), its settings (work mode, SOS numbers, Do Not Disturb, safe zones) and remote actions (find watch, remote photo, listen in, restart, position history).

Find this integration useful? You can support its development:

<a href="https://buymeacoffee.com/ghis" target="_blank"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="41" width="174"></a>

> **Technical note:** SaveFamily runs on the shared 3G Electronics backend (`myaqsh.com`), the same platform used by YQT Smart, SeTracker and CarePro+. This integration is inspired by the open-source project [yqt-smart-api](https://github.com/Niek/yqt-smart-api). How each feature was derived from the app, and how far it has been verified, is documented in [docs/REVERSE_ENGINEERING.md](docs/REVERSE_ENGINEERING.md).
>
> Watches managed by the newer **SaveFamily Connect** app use a separate SaveFamily platform. They are supported too, with everything above except the work mode select, the GSM signal and the SOS numbers, Do Not Disturb and position history actions: see [SaveFamily Connect](#savefamily-connect) and [docs/CONNECT.md](docs/CONNECT.md).

---

## Installation

Home Assistant 2024.5 or later is required. The YAML examples in this README use the syntax of Home Assistant 2024.10 and later. On an earlier version, rename `triggers:` and `actions:` to `trigger:` and `action:`, `trigger:` to `platform:` inside each trigger, and `action:` to `service:` inside each step.

### Via HACS (recommended)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ghislaingaillot&repository=savefamily-hacs&category=integration)

Click the button above, then **Download** in HACS, then restart Home Assistant.

<details>
<summary>Manual steps (if the button doesn't work)</summary>

1. Open HACS in Home Assistant
2. Go to **Integrations** → ⋮ → **Custom repositories**
3. Add the URL: `https://github.com/ghislaingaillot/savefamily-hacs`
4. Category: **Integration**
5. Search for **SaveFamily** and click **Download**
6. Restart Home Assistant

</details>

### Manual installation

1. Download the [latest release](https://github.com/ghislaingaillot/savefamily-hacs/releases/latest)
2. Copy the `custom_components/savefamily/` folder into your `config/custom_components/` directory
3. Restart Home Assistant

---

## Configuration

1. Go to **Settings** → **Devices & Services** → **Add Integration**
2. Search for **SaveFamily**
3. Choose the app the watch is managed with: **SaveFamily Classic** (`com.tgelec.savefamily`) or **SaveFamily Connect** (`com.savefamily.app`). Check the app on your phone: a watch only works with one of them.

### SaveFamily Classic

Fill in the form:

| Field | Description |
|-------|-------------|
| **Region** | Geographic server. Use `europe` for France/Spain |
| **Login** | Email or phone number of your SaveFamily account |
| **Password** | Your SaveFamily account password |
| **App ID** *(advanced)* | Application identifier — leave the default value |

> **Connection issue?** If you get an "Invalid authentication" error, see the [Troubleshooting](#troubleshooting) section.

### SaveFamily Connect

1. Enter the **email** and **password** of your SaveFamily Connect account.
2. SaveFamily emails you a login code, as when you log in to the app on a new device. Enter it in the next step. If it does not arrive or has expired, tick "Send me a new code" and submit.

The password is not stored: Home Assistant keeps a session token that SaveFamily renews on every refresh. If Home Assistant stays off for more than 30 days, it asks you to log in again (password, then a new code).

Connect watches get the device tracker, battery, last fix, steps, online and location stale entities, the battery low, in safe zone, last connection, location interval and sound mode entities, the alarm event (with the Connect-only types `disconnected`, `reconnected`, `standstill`, `abnormal_heart_rate` and `movement`), the SOS numbers (the watch's emergency contacts), safe zones and Do Not Disturb sensors, the latest photo, and the buttons of the commands the watch advertises. The call back action works on Connect watches too. Not available on Connect yet: the work mode select, the GSM signal sensor, and the set SOS numbers, set Do Not Disturb and position history actions. Details in [docs/CONNECT.md](docs/CONNECT.md).

You can add several accounts, for example one per parent. A watch listed by several of them gets a single set of entities, handled by one account at a time. Another account takes the watch over, with the same entities, when that account's entry is unloaded, or has failed or no longer listed the watch for 15 minutes.

---

## Available entities

The integration creates the following entities for **each watch** linked to the account. Entity IDs are derived from the entity names in Home Assistant's language; the examples below are for an English installation (a French one gives `_localisation`, `_batterie`, etc.).

### Device Tracker

| Entity | Description |
|--------|-------------|
| `device_tracker.<name>_location` | Real-time GPS position on the Home Assistant map |

Extra attributes: `did`, `did_id`, `model`, `address`, `speed_kmh`, `direction_degrees`, `accuracy_m`, `position_timestamp`, `poll_status`, `poll_message`

### Sensors

| Entity | Unit | Description |
|--------|------|-------------|
| `sensor.<name>_battery` | % | Watch battery level |
| `sensor.<name>_last_fix` | timestamp | Timestamp of the last GPS update |
| `sensor.<name>_steps` | steps | Daily step count *(model-dependent)* |
| `sensor.<name>_do_not_disturb_schedule` | — | Configured Do Not Disturb schedule *(compatible watches only, see below)* |
| `sensor.<name>_safe_zones` | — | Number of safe zones; the list (name, coordinates, radius, enabled) is in the `zones` attribute |
| `sensor.<name>_sos_numbers` | — | Number of SOS numbers *(diagnostic)*; `numbers` and `center_number` attributes |
| `sensor.<name>_gsm_signal` | — | Raw GSM signal value returned by the server *(diagnostic)* |
| `sensor.<name>_last_connection` | timestamp | When the watch last reached the server *(Connect only, diagnostic)* |
| `sensor.<name>_location_interval` | s | Interval between location reports *(Connect only, diagnostic)* |
| `sensor.<name>_sound_mode` | — | Vibration and ringing, ringing, vibration or silent *(Connect only, diagnostic)* |

### Alarms (Event)

| Entity | Description |
|--------|-------------|
| `event.<name>_alarm` | Fires for every new alarm reported by the watch |

Event types: `sos`, `low_battery`, `geofence_exit`, `geofence_enter`, `watch_removed`, `fall`, `home_school_arrival`, `home_school_departure`, `auth_code`, `mode_change`, `other`. Attributes: `alarm_id`, `type_code`, `message`, `created`.

Each alarm is also fired on the event bus as `savefamily_alarm` (data: `did`, `watch`, `alarm_id`, `type`, `type_code`, `message`, `created`). Alarms already present when Home Assistant starts are not replayed. To act on an alarm, trigger on this bus event: unlike the state of the alarm entity, it is fired for every new alarm. Example automation:

```yaml
triggers:
  - trigger: event
    event_type: savefamily_alarm
    event_data:
      type: sos
actions:
  - action: notify.mobile_app_my_phone
    data:
      message: "SOS triggered on {{ trigger.event.data.watch }}!"
```

With several watches, add `did: "<did>"` under `event_data` (the `did` attribute of the watch's device tracker) to limit the automation to one watch. Avoid a `state` trigger on the `event_type` attribute of `event.<name>_alarm`: it does not fire for a second SOS in a row, since the attribute keeps the same value, and it fires again when the entity becomes available after an outage.

### Select

| Entity | Description |
|--------|-------------|
| `select.<name>_work_mode` | Position upload interval: real-time (1 min), normal (10 min), power saving (1 h) |

### Image

| Entity | Description |
|--------|-------------|
| `image.<name>_latest_photo` | Latest photo of the photo wall (remote capture or sent from the watch) |

### Binary Sensors

| Entity | Class | Description |
|--------|-------|-------------|
| `binary_sensor.<name>_online` | connectivity | On Connect, the connection state the server reports. Otherwise `ON` if the last position (or the watch's last connection) is less than 15 minutes old |
| `binary_sensor.<name>_location_stale` | problem | `ON` if the last position is older than 30 minutes |
| `binary_sensor.<name>_battery_low` | battery | `ON` when the server flags the battery as low *(Connect only)* |
| `binary_sensor.<name>_in_a_safe_zone` | presence | `ON` when the server places the watch inside one of its safe zones *(Connect only, disabled by default)* |

### Buttons

| Entity | Description |
|--------|-------------|
| `button.<name>_refresh_location` | Sends a GPS poll command to the watch to force an immediate update |
| `button.<name>_find_watch` | Makes the watch ring so you can find it |
| `button.<name>_take_photo` | Remote photo capture; the image refreshes one minute later |
| `button.<name>_restart` | Restarts the watch *(configuration)* |
| `button.<name>_power_off` | Powers the watch off *(configuration, disabled by default: the watch must then be switched on by hand)* |

When the watch is offline, a persistent notification says so instead of an error.

### Actions

| Action | Description |
|--------|-------------|
| `savefamily.set_dnd_schedule` | Do Not Disturb schedule (see below) |
| `savefamily.set_sos_numbers` | Replaces the SOS numbers (up to 5) |
| `savefamily.call_back` | Listen in: the watch silently calls the given number |
| `savefamily.get_position_history` | Returns the positions recorded over a period of at most 24 hours |

```yaml
action: savefamily.set_sos_numbers
target:
  device_id: YOUR_WATCH_DEVICE_ID
data:
  numbers:
    - "0612345678"
    - "0698765432"
```

```yaml
action: savefamily.get_position_history
target:
  device_id: YOUR_WATCH_DEVICE_ID
data:
  start: "2026-11-01 08:00:00"
  end: "2026-11-01 18:00:00"
response_variable: history
```

`get_position_history` times are in Home Assistant local time. The response is keyed by watch id (`did`) and holds a `positions` list (`latitude`, `longitude`, `timestamp`, `speed`, `datatype`).

### Do Not Disturb schedule

On watches that support it (they advertise `DC:2` in their configuration), the integration adds a sensor showing the configured Do Not Disturb schedule, for example `08:00-15:00:mon,tue,wed,thu,fri`, or `off` when no period is enabled. The periods are also available in its `periods` attribute. This is the configured schedule, not the watch's current Do Not Disturb state. It refreshes every 30 minutes and right after a change.

The **`savefamily.set_dnd_schedule`** action writes the schedule, from Developer Tools, a script or an automation:

```yaml
action: savefamily.set_dnd_schedule
target:
  device_id: YOUR_WATCH_DEVICE_ID
data:
  periods:
    - "08:00-12:00:mon,tue,wed,thu,fri"
    - "13:30-16:30:mon,tue,thu,fri"
```

- Up to 4 periods, as `START-END:DAYS` with days among `sun,mon,tue,wed,thu,fri,sat`.
- Times use the watch's local clock; the start must be before the end (no overnight period).
- The action replaces the whole schedule: omitted slots are cleared. Pass `periods: []` to clear it.
- Device, entity, area and label targets are supported; watches without Do Not Disturb support are skipped.

---

## Dashboard example

![Dashboard card example](docs/images/dashboard-card.png)

A ready-to-paste section for a Sections view: status of the watch (location, battery, network, location rate, steps, Do Not Disturb, safe zones, last alert), buttons for the commands and the latest photo. It works with Classic and Connect watches and needs [button-card](https://github.com/custom-cards/button-card). The YAML and the setup steps are in [docs/DASHBOARD.md](docs/DASHBOARD.md).

---

## Data refresh

The integration polls the API every **5 minutes** (position, battery, signal, alarms). Settings (work mode, SOS numbers, Do Not Disturb, safe zones, latest photo) are read every **30 minutes** and right after a change. The refresh button sends an asynchronous command to the watch, then triggers a new poll 20 seconds later. Connect watches are polled at the same intervals.

---

## Troubleshooting

### Authentication error — "Invalid authentication"

The server rejected the login (`Either account is not registered, Area selected below is incorrect or your entry may contain spaces.` in the Home Assistant logs). Check, in this order:

1. **Region** — an account only exists on one regional server. Log out of the SaveFamily app: the login screen shows the selected area. Choose the same region in Home Assistant.
2. **Login** — use exactly the identifier you use in the app: if the account was created with a phone number, enter the phone number (same format), not the email.
3. **Password** — log out and back into the app with the same password to make sure it is still valid.
4. **App** — the Classic option only supports watches managed through the **SaveFamily Classic** app on the `myaqsh.com` backend (Android package `com.tgelec.savefamily`). If the Classic app says the watch works with the newer app, or you use **SaveFamily Connect**, remove the entry and add it again choosing [SaveFamily Connect](#savefamily-connect).

The **App ID** field is not involved: the server returns the same response whatever its value, so keep the default (`aaagg11145`).

> Intercepting the app traffic with mitmproxy no longer works since v0.4.1: the API now uses mutual TLS with encrypted payloads. It is not needed anyway.

### A new feature (v0.6.0) shows nothing or fails

Alarms, signal, work mode, SOS numbers, safe zones, photos, remote commands and position history come from an analysis of the app and had not all been tested on a real watch when they were released (see [docs/REVERSE_ENGINEERING.md](docs/REVERSE_ENGINEERING.md)). An entity that stays `unknown` usually means the server rejected that request: enable debug logs (below) and open an [issue](https://github.com/ghislaingaillot/savefamily-hacs/issues) with the `v2_…` / `findDevice…` lines. These failures never block location updates.

### Enable debug logs

Add to `configuration.yaml`:

```yaml
logger:
  default: warning
  logs:
    custom_components.savefamily: debug
```

---

## Contributing

Contributions are welcome! To suggest an improvement or report a bug:

1. Open an [issue](https://github.com/ghislaingaillot/savefamily-hacs/issues) using the appropriate template
2. Or submit a Pull Request

---

## Credits

- [Niek](https://github.com/Niek) for the [yqt-smart-api](https://github.com/Niek/yqt-smart-api) project and the reverse engineering documentation of the 3G Electronics / myaqsh.com platform
- [madrover](https://github.com/madrover) for the Connect device state entities, the alert deduplication and the Connect config flow tests ([#9](https://github.com/ghislaingaillot/savefamily-hacs/pull/9))
- [SaveFamily](https://savefamily.es) for the connected watches

---

## License

This project is licensed under the [MIT License](LICENSE).

---

## Disclaimer

This is an unofficial project, not affiliated with SaveFamily. It is provided "as is", without warranty of any kind. Use at your own risk.

---
---

# SaveFamily — Intégration Home Assistant

Intégration Home Assistant non officielle pour les montres connectées **SaveFamily** (montres GPS pour enfants).

Cette intégration expose la position GPS, le niveau de batterie, le compteur de pas et le statut de connexion de chaque montre dans Home Assistant, ainsi que les alarmes de la montre (SOS, batterie faible, zones de sécurité, retrait, chute), ses réglages (mode de fonctionnement, numéros SOS, Ne pas déranger, zones de sécurité) et des actions à distance (faire sonner, photo à distance, écoute, redémarrage, historique des positions).

Cette intégration vous est utile ? Vous pouvez soutenir son développement :

<a href="https://buymeacoffee.com/ghis" target="_blank"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="41" width="174"></a>

> **Note technique** : SaveFamily utilise la plateforme backend partagée de 3G Electronics (`myaqsh.com`), identique à YQT Smart, SeTracker et CarePro+. Cette intégration est adaptée du projet open-source [yqt-smart-api](https://github.com/Niek/yqt-smart-api). L'origine de chaque fonction dans l'application, et son niveau de vérification, sont décrits dans [docs/REVERSE_ENGINEERING.md](docs/REVERSE_ENGINEERING.md#analyse-de-lapplication-savefamily-v060).
>
> Les montres gérées par la nouvelle application **SaveFamily Connect** utilisent une plateforme SaveFamily distincte. Elles sont aussi prises en charge, avec tout ce qui précède sauf le choix du mode de fonctionnement, le signal GSM et les actions de numéros SOS, de Ne pas déranger et d'historique des positions : voir [SaveFamily Connect](#savefamily-connect-1) et [docs/CONNECT.md](docs/CONNECT.md#backend-savefamily-connect).

---

## Installation

Home Assistant 2024.5 ou plus récent est nécessaire. Les exemples YAML de ce README utilisent la syntaxe de Home Assistant 2024.10 et suivantes. Sur une version antérieure, renommez `triggers:` et `actions:` en `trigger:` et `action:`, `trigger:` en `platform:` dans chaque déclencheur, et `action:` en `service:` dans chaque étape.

### Via HACS (recommandé)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ghislaingaillot&repository=savefamily-hacs&category=integration)

Cliquez sur le bouton ci-dessus, puis sur **Télécharger** dans HACS, puis redémarrez Home Assistant.

<details>
<summary>Étapes manuelles (si le bouton ne fonctionne pas)</summary>

1. Ouvrir HACS dans Home Assistant
2. Aller dans **Intégrations** → ⋮ → **Dépôts personnalisés**
3. Ajouter l'URL : `https://github.com/ghislaingaillot/savefamily-hacs`
4. Catégorie : **Integration**
5. Rechercher **SaveFamily** et cliquer sur **Télécharger**
6. Redémarrer Home Assistant

</details>

### Installation manuelle

1. Télécharger la [dernière version](https://github.com/ghislaingaillot/savefamily-hacs/releases/latest)
2. Copier le dossier `custom_components/savefamily/` dans votre répertoire `config/custom_components/`
3. Redémarrer Home Assistant

---

## Configuration

1. Aller dans **Paramètres** → **Appareils et services** → **Ajouter une intégration**
2. Rechercher **SaveFamily**
3. Choisir l'application qui gère la montre : **SaveFamily Classic** (`com.tgelec.savefamily`) ou **SaveFamily Connect** (`com.savefamily.app`). Vérifiez l'application sur votre téléphone : une montre ne fonctionne qu'avec l'une des deux.

### SaveFamily Classic

Remplir le formulaire :

| Champ | Description |
|-------|-------------|
| **Région** | Serveur géographique. Choisir `europe` pour la France/Espagne |
| **Compte** | Email ou numéro de téléphone du compte SaveFamily |
| **Mot de passe** | Mot de passe du compte SaveFamily |
| **App ID** *(avancé)* | Identifiant d'application — laisser la valeur par défaut |

> **Problème de connexion ?** Si vous obtenez une erreur "Authentification invalide", voir la section [Dépannage](#dépannage).

### SaveFamily Connect

1. Saisir l'**email** et le **mot de passe** du compte SaveFamily Connect.
2. SaveFamily vous envoie un code de connexion par email, comme lorsque vous vous connectez à l'application sur un nouvel appareil. Saisissez-le à l'étape suivante. S'il n'arrive pas ou a expiré, cochez « M'envoyer un nouveau code » et validez.

Le mot de passe n'est pas conservé : Home Assistant garde un jeton de session que SaveFamily renouvelle à chaque rafraîchissement. Si Home Assistant reste éteint plus de 30 jours, il vous demande de vous reconnecter (mot de passe, puis un nouveau code).

Les montres Connect disposent du suivi de position, de la batterie, de la dernière position, des pas, de l'état en ligne et de la position périmée, de la batterie faible, de la présence dans une zone de sécurité, de la dernière connexion, de l'intervalle de localisation et du mode sonore, de l'événement d'alarme (avec les types propres à Connect `disconnected`, `reconnected`, `standstill`, `abnormal_heart_rate` et `movement`), des capteurs de numéros SOS (contacts d'urgence de la montre), de zones de sécurité et de Ne pas déranger, de la dernière photo, et des boutons des commandes que la montre annonce. L'action de rappel fonctionne aussi sur les montres Connect. Pas encore disponibles sur Connect : le choix du mode de fonctionnement, le capteur de signal GSM et les actions de modification des numéros SOS, de Ne pas déranger et d'historique des positions. Détails dans [docs/CONNECT.md](docs/CONNECT.md#backend-savefamily-connect).

Vous pouvez ajouter plusieurs comptes, par exemple un par parent. Une montre listée par plusieurs d'entre eux n'a qu'un seul jeu d'entités, géré par un compte à la fois. Un autre compte reprend la montre, avec les mêmes entités, quand l'entrée de ce compte est déchargée, ou est en échec ou ne liste plus la montre depuis 15 minutes.

---

## Entités disponibles

L'intégration crée les entités suivantes pour **chaque montre** associée au compte. Les identifiants d'entités sont dérivés des noms dans la langue de Home Assistant ; les exemples ci-dessous correspondent à une installation en français.

### Device Tracker

| Entité | Description |
|--------|-------------|
| `device_tracker.<nom>_localisation` | Position GPS en temps réel sur la carte Home Assistant |

Attributs supplémentaires : `did`, `did_id`, `model`, `address`, `speed_kmh`, `direction_degrees`, `accuracy_m`, `position_timestamp`, `poll_status`, `poll_message`

### Capteurs (Sensors)

| Entité | Unité | Description |
|--------|-------|-------------|
| `sensor.<nom>_batterie` | % | Niveau de charge de la montre |
| `sensor.<nom>_derniere_position` | timestamp | Horodatage de la dernière mise à jour GPS |
| `sensor.<nom>_pas` | steps | Nombre de pas du jour *(selon le modèle)* |
| `sensor.<nom>_programme_ne_pas_deranger` | — | Programme Ne pas déranger configuré *(montres compatibles uniquement, voir ci-dessous)* |
| `sensor.<nom>_zones_de_securite` | — | Nombre de zones de sécurité ; la liste (nom, coordonnées, rayon, active) est dans l'attribut `zones` |
| `sensor.<nom>_numeros_sos` | — | Nombre de numéros SOS *(diagnostic)* ; attributs `numbers` et `center_number` |
| `sensor.<nom>_signal_gsm` | — | Valeur brute du signal GSM renvoyée par le serveur *(diagnostic)* |
| `sensor.<nom>_derniere_connexion` | timestamp | Dernière connexion de la montre au serveur *(Connect uniquement, diagnostic)* |
| `sensor.<nom>_intervalle_de_localisation` | s | Intervalle entre deux remontées de position *(Connect uniquement, diagnostic)* |
| `sensor.<nom>_mode_sonore` | — | Vibreur et sonnerie, sonnerie, vibreur ou silencieux *(Connect uniquement, diagnostic)* |

### Alarmes (Event)

| Entité | Description |
|--------|-------------|
| `event.<nom>_alarme` | Se déclenche à chaque nouvelle alarme de la montre |

Types d'événement : `sos`, `low_battery`, `geofence_exit`, `geofence_enter`, `watch_removed`, `fall`, `home_school_arrival`, `home_school_departure`, `auth_code`, `mode_change`, `other`. Attributs : `alarm_id`, `type_code`, `message`, `created`.

Chaque alarme est aussi envoyée sur le bus d'événements sous `savefamily_alarm` (données : `did`, `watch`, `alarm_id`, `type`, `type_code`, `message`, `created`). Les alarmes déjà présentes au démarrage de Home Assistant ne sont pas rejouées. Pour réagir à une alarme, utilisez cet événement du bus comme déclencheur : contrairement à l'état de l'entité d'alarme, il est envoyé pour chaque nouvelle alarme. Exemple d'automatisation :

```yaml
triggers:
  - trigger: event
    event_type: savefamily_alarm
    event_data:
      type: sos
actions:
  - action: notify.mobile_app_mon_telephone
    data:
      message: "SOS déclenché sur {{ trigger.event.data.watch }} !"
```

Avec plusieurs montres, ajoutez `did: "<did>"` sous `event_data` (l'attribut `did` du suivi de la montre) pour limiter l'automatisation à une seule montre. Évitez un déclencheur `state` sur l'attribut `event_type` de `event.<nom>_alarme` : il ne se déclenche pas pour un second SOS d'affilée, car l'attribut garde la même valeur, et il se déclenche de nouveau quand l'entité redevient disponible après une panne.

### Sélecteur (Select)

| Entité | Description |
|--------|-------------|
| `select.<nom>_mode_de_fonctionnement` | Fréquence de remontée de la position : temps réel (1 min), normal (10 min), économie d'énergie (1 h) |

### Image

| Entité | Description |
|--------|-------------|
| `image.<nom>_derniere_photo` | Dernière photo du mur de photos (photo à distance ou envoyée par la montre) |

### Capteurs binaires (Binary Sensors)

| Entité | Classe | Description |
|--------|--------|-------------|
| `binary_sensor.<nom>_en_ligne` | connectivity | Sur Connect, l'état de connexion indiqué par le serveur. Sinon `ON` si la dernière position (ou la dernière connexion de la montre) date de moins de 15 minutes |
| `binary_sensor.<nom>_position_obsolete` | problem | `ON` si la dernière position a plus de 30 minutes |
| `binary_sensor.<nom>_batterie_faible` | battery | `ON` quand le serveur signale une batterie faible *(Connect uniquement)* |
| `binary_sensor.<nom>_dans_une_zone_de_securite` | presence | `ON` quand le serveur place la montre dans une de ses zones de sécurité *(Connect uniquement, désactivé par défaut)* |

### Boutons (Buttons)

| Entité | Description |
|--------|-------------|
| `button.<nom>_rafraichir_la_position` | Envoie une commande GPS à la montre pour forcer une mise à jour immédiate |
| `button.<nom>_faire_sonner_la_montre` | Fait sonner la montre pour la retrouver |
| `button.<nom>_prendre_une_photo` | Prise de photo à distance ; l'image est rafraîchie une minute plus tard |
| `button.<nom>_redemarrer` | Redémarre la montre *(configuration)* |
| `button.<nom>_eteindre` | Éteint la montre *(configuration, désactivé par défaut : la montre devra être rallumée à la main)* |

Si la montre est hors ligne, une notification persistante l'indique au lieu d'une erreur.

### Actions

| Action | Description |
|--------|-------------|
| `savefamily.set_dnd_schedule` | Programme Ne pas déranger (voir ci-dessous) |
| `savefamily.set_sos_numbers` | Remplace les numéros SOS (5 maximum) |
| `savefamily.call_back` | Écoute à distance : la montre appelle discrètement le numéro donné |
| `savefamily.get_position_history` | Renvoie les positions enregistrées sur une période de 24 h maximum |

```yaml
action: savefamily.set_sos_numbers
target:
  device_id: ID_DE_LA_MONTRE
data:
  numbers:
    - "0612345678"
    - "0698765432"
```

```yaml
action: savefamily.get_position_history
target:
  device_id: ID_DE_LA_MONTRE
data:
  start: "2026-11-01 08:00:00"
  end: "2026-11-01 18:00:00"
response_variable: historique
```

Les heures de `get_position_history` sont en heure locale de Home Assistant. La réponse est indexée par identifiant de montre (`did`) et contient la liste `positions` (`latitude`, `longitude`, `timestamp`, `speed`, `datatype`).

### Programme Ne pas déranger

Sur les montres compatibles (celles qui annoncent `DC:2` dans leur configuration), l'intégration ajoute un capteur qui affiche le programme Ne pas déranger configuré, par exemple `08:00-15:00:mon,tue,wed,thu,fri`, ou `off` si aucun créneau n'est actif. Les créneaux sont aussi disponibles dans son attribut `periods`. Il s'agit du programme configuré, pas de l'état actuel de la montre. Il est rafraîchi toutes les 30 minutes et juste après une modification.

L'action **`savefamily.set_dnd_schedule`** permet de modifier le programme, depuis les Outils de développement, un script ou une automatisation :

```yaml
action: savefamily.set_dnd_schedule
target:
  device_id: ID_DE_LA_MONTRE
data:
  periods:
    - "08:00-12:00:mon,tue,wed,thu,fri"
    - "13:30-16:30:mon,tue,thu,fri"
```

- Jusqu'à 4 créneaux, au format `DÉBUT-FIN:JOURS` avec les jours parmi `sun,mon,tue,wed,thu,fri,sat`.
- Les heures sont celles de la montre ; le début doit précéder la fin (pas de créneau à cheval sur minuit).
- L'action remplace tout le programme : les créneaux omis sont effacés. Passer `periods: []` pour tout effacer.
- Les cibles appareil, entité, pièce et label sont acceptées ; les montres non compatibles sont ignorées.

---

## Exemple de carte dashboard

![Exemple de carte dashboard](docs/images/dashboard-card-fr.png)

Une section prête à coller pour une vue en sections : état de la montre (position, batterie, réseau, fréquence de localisation, pas, Ne pas déranger, zones de sécurité, dernière alerte), boutons des commandes et dernière photo. Elle fonctionne avec les montres Classic et Connect et nécessite [button-card](https://github.com/custom-cards/button-card). Le YAML et la mise en place sont dans [docs/DASHBOARD.md](docs/DASHBOARD.md#exemple-de-tableau-de-bord).

---

## Mise à jour des données

L'intégration interroge l'API toutes les **5 minutes** (position, batterie, signal, alarmes). Les réglages (mode de fonctionnement, numéros SOS, Ne pas déranger, zones de sécurité, dernière photo) sont relus toutes les **30 minutes** et juste après une modification. Le bouton "Rafraîchir la position" envoie une commande asynchrone à la montre, puis relance une interrogation 20 secondes plus tard. Les montres Connect sont interrogées aux mêmes intervalles.

---

## Dépannage

### Erreur d'authentification — "Authentification invalide"

Le serveur a refusé la connexion (`Either account is not registered, Area selected below is incorrect or your entry may contain spaces.` dans les logs de Home Assistant). Vérifier, dans l'ordre :

1. **Région** — un compte n'existe que sur un seul serveur régional. Se déconnecter de l'application SaveFamily : l'écran de connexion affiche la zone sélectionnée. Choisir la même région dans Home Assistant.
2. **Compte** — saisir exactement l'identifiant utilisé dans l'application : si le compte a été créé avec un numéro de téléphone, saisir le numéro (même format), pas l'email.
3. **Mot de passe** — se déconnecter puis se reconnecter dans l'application avec le même mot de passe pour vérifier qu'il est toujours valide.
4. **Application** — l'option Classic ne prend en charge que les montres gérées par l'application **SaveFamily Classic** sur le backend `myaqsh.com` (package Android `com.tgelec.savefamily`). Si l'application Classic indique que la montre fonctionne avec la nouvelle application, ou si vous utilisez **SaveFamily Connect**, supprimez l'entrée et ajoutez-la à nouveau en choisissant [SaveFamily Connect](#savefamily-connect-1).

Le champ **App ID** n'est pas en cause : le serveur renvoie la même réponse quelle que soit sa valeur, garder la valeur par défaut (`aaagg11145`).

> L'interception du trafic de l'application avec mitmproxy ne fonctionne plus depuis la v0.4.1 : l'API utilise désormais du TLS mutuel avec des données chiffrées. Ce n'est de toute façon plus nécessaire.

### Une nouvelle fonction (v0.6.0) n'affiche rien ou échoue

Alarmes, signal, mode de fonctionnement, numéros SOS, zones de sécurité, photos, commandes à distance et historique des positions proviennent d'une analyse de l'application et n'avaient pas tous été testés sur une vraie montre à leur sortie (voir [docs/REVERSE_ENGINEERING.md](docs/REVERSE_ENGINEERING.md#analyse-de-lapplication-savefamily-v060)). Une entité qui reste `inconnu` signifie en général que le serveur a refusé la requête : activez les logs de debug (ci-dessous) et ouvrez une [issue](https://github.com/ghislaingaillot/savefamily-hacs/issues) avec les lignes `v2_…` / `findDevice…`. Ces échecs ne bloquent jamais la mise à jour de la position.

### Activer les logs de debug

Ajouter dans `configuration.yaml` :

```yaml
logger:
  default: warning
  logs:
    custom_components.savefamily: debug
```

---

## Contribution

Les contributions sont les bienvenues ! Pour proposer une amélioration ou signaler un bug :

1. Ouvrir une [issue](https://github.com/ghislaingaillot/savefamily-hacs/issues) en utilisant le template approprié
2. Ou soumettre une Pull Request

---

## Crédits

- [Niek](https://github.com/Niek) pour le projet [yqt-smart-api](https://github.com/Niek/yqt-smart-api) et la documentation de reverse engineering de la plateforme 3G Electronics / myaqsh.com
- [madrover](https://github.com/madrover) pour les entités d'état des montres Connect, la déduplication des alertes et les tests de configuration Connect ([#9](https://github.com/ghislaingaillot/savefamily-hacs/pull/9))
- [SaveFamily](https://savefamily.es) pour les montres connectées

---

## Licence

Ce projet est sous licence [MIT](LICENSE).

---

## Avertissement

Cette intégration est un projet non officiel, sans lien avec SaveFamily. Elle est fournie "telle quelle", sans garantie d'aucune sorte. Utilisez-la à vos propres risques.
