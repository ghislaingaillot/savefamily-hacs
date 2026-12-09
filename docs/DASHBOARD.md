# Dashboard example

[Version française](#exemple-de-tableau-de-bord)

![Dashboard card example](images/dashboard-card.png)

A section for a [Sections view](https://www.home-assistant.io/dashboards/sections/) showing one watch:

- a status card: location, battery, network, location rate, steps, Do Not Disturb, safe zones and the last alert;
- four buttons: locate, ring, take a photo, restart;
- the latest photo from the watch.

The card works with Classic and Connect watches. A line whose entity the watch does not have is hidden: the GSM signal and work mode on Connect, for example.

## Requirements

- Home Assistant 2024.11 or later.
- [button-card](https://github.com/custom-cards/button-card), installed from HACS (Frontend).

## Setup

1. Open the dashboard, select the pencil, then **⋮ → Raw configuration editor**.
2. Add the two templates below at the top level of the configuration, next to `views:`. If the dashboard already has `button_card_templates:`, add only the two entries under it.
3. Save, then in a Sections view add a section, open its **⋮ → Edit in YAML** and paste the section below.
4. Replace `alex` with the name of your watch's entities everywhere (for example `sensor.alex_battery` becomes `sensor.sam_battery`), and `Alex` with the child's name: in the heading, in `"name"` and in the two confirmations.

Entity ids depend on the language Home Assistant had when the integration was set up. This version uses the English ids; the [French version](#exemple-de-tableau-de-bord) uses the French ones. Check yours in **Settings → Devices & services → SaveFamily**.

Optional: create a `person.alex` entity with a picture to show it instead of the watch icon.

### Templates

```yaml
button_card_templates:
  savefamily_base:
    show_name: false
    show_icon: false
    show_state: false
    show_label: false
    tap_action:
      action: more-info
    hold_action:
      action: none
    styles:
      card:
      - padding: 16px
      - overflow: hidden
      - box-shadow: none
      grid:
      - grid-template-areas: '"c"'
      - grid-template-columns: 1fr
      custom_fields:
        c:
        - width: 100%
        - text-align: left
  savefamily_action:
    template: savefamily_base
    styles:
      card:
      - padding: 0 12px
      - height: 100%
      grid:
      - height: 100%
      custom_fields:
        c:
        - height: 100%
    custom_fields:
      c: |-
        [[[
        const hex = (c, a) => { const n = parseInt(c.slice(1), 16); return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`; };
        const c = variables.color || '#4F8CFF';
        return `<div style="display:flex;align-items:center;gap:10px;min-width:0;height:100%">
          <div style="width:32px;height:32px;border-radius:10px;background:${hex(c, .16)};display:flex;align-items:center;justify-content:center;flex:none">
            <ha-icon icon="${variables.icon}" style="margin:0;--mdc-icon-size:18px;width:18px;height:18px;color:${c};display:flex"></ha-icon></div>
          <div style="font-size:13px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${variables.label}</div>
        </div>`;
        ]]]
```

### Section

```yaml
type: grid
cards:
- type: heading
  heading: Alex · watch
  icon: mdi:watch-variant
  heading_style: title
- type: custom:button-card
  template: savefamily_base
  entity: device_tracker.alex_location
  triggers_update:
  - device_tracker.alex_location
  - binary_sensor.alex_online
  - binary_sensor.alex_location_stale
  - binary_sensor.alex_battery_low
  - sensor.alex_battery
  - sensor.alex_last_fix
  - sensor.alex_last_connection
  - sensor.alex_gsm_signal
  - select.alex_work_mode
  - sensor.alex_location_interval
  - sensor.alex_steps
  - sensor.alex_do_not_disturb_schedule
  - sensor.alex_safe_zones
  - sensor.alex_sos_numbers
  - event.alex_alarm
  - person.alex
  custom_fields:
    c: |-
      [[[
      // Entities of the watch: replace alex with the name of yours.
      const E = {
        "tracker": "device_tracker.alex_location",
        "online": "binary_sensor.alex_online",
        "stale": "binary_sensor.alex_location_stale",
        "battery_low": "binary_sensor.alex_battery_low",
        "battery": "sensor.alex_battery",
        "last_fix": "sensor.alex_last_fix",
        "last_connection": "sensor.alex_last_connection",
        "signal": "sensor.alex_gsm_signal",
        "mode": "select.alex_work_mode",
        "interval": "sensor.alex_location_interval",
        "steps": "sensor.alex_steps",
        "dnd": "sensor.alex_do_not_disturb_schedule",
        "zones": "sensor.alex_safe_zones",
        "sos": "sensor.alex_sos_numbers",
        "alarm": "event.alex_alarm",
        "person": "person.alex"
      };
      const T = {"locale": "en-GB", "pct": "%", "name": "Alex", "watch": "SaveFamily watch", "home": "Home", "away": "Away", "unknownPos": "Unknown location", "offline": "Watch offline", "oldPos": "Old location", "now": "just now", "min": "{n} min ago", "h": "{n} h ago", "d": "{n} d ago", "battery": "Battery", "batteryLow": "Battery low", "position": "Location", "fixed": "fix {ago}", "speed": "at {n} km/h", "network": "Network", "online": "Online", "offlineShort": "Offline", "gsm": "GSM signal {q} ({n})", "excellent": "excellent", "good": "good", "fair": "fair", "weak": "weak", "seen": "seen {ago}", "mode": "Mode", "locating": "Reporting", "every": "every {n} min", "everyH": "every {n} h", "realtime": "Real time", "realtimeSub": "location every minute", "normal": "Normal", "normalSub": "location every 10 min", "saving": "Power saving", "savingSub": "location every hour", "steps": "Steps today", "noSteps": "No pedometer data", "pedometer": "Watch pedometer", "dnd": "Do not disturb", "dndOn": "On now", "dndOnSub": "The watch is silent", "periods": ["{n} period", "{n} periods"], "noDnd": "No schedule", "safety": "Safety", "zones": ["{n} zone", "{n} zones"], "sosN": "{n} SOS no.", "lastAlert": "Last alert", "none": "None", "sinceStart": "since start-up"};
      const S = (id) => states[id] ? states[id].state : undefined;
      const A = (id, a) => states[id] ? states[id].attributes[a] : undefined;
      // Entities a watch does not have (GSM signal on Connect, work mode...) hide their line.
      const has = (id) => !!states[id];
      const ok = (x) => x !== undefined && x !== null && !['unknown', 'unavailable', 'none', ''].includes(String(x).toLowerCase());
      const num = (id) => { const x = parseFloat(S(id)); return isNaN(x) ? null : x; };
      const fmt = (x, d = 0) => x === null || x === undefined || isNaN(x) ? '—' : Number(x).toLocaleString(T.locale, {minimumFractionDigits: d, maximumFractionDigits: d});
      const t = (s, v = {}) => s.replace(/\{(\w+)\}/g, (_, k) => v[k]);
      const plural = (forms, n) => t(forms[n > 1 ? 1 : 0], {n});
      const hex = (c, a) => { const n = parseInt(c.slice(1), 16); return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`; };
      const icon = (i, size, color) => `<ha-icon icon="${i}" style="margin:0;--mdc-icon-size:${size}px;width:${size}px;height:${size}px;color:${color || 'currentColor'};display:flex;flex:none"></ha-icon>`;
      const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
      const ago = (time) => { const m = Math.max(0, Math.round((Date.now() - new Date(time)) / 60000)); if (!ok(time) || isNaN(m)) return '';
        return m < 1 ? T.now : m < 60 ? t(T.min, {n: m}) : m < 1440 ? t(T.h, {n: Math.floor(m / 60)}) : t(T.d, {n: Math.floor(m / 1440)}); };
      const hhmm = (time) => new Date(time).toLocaleTimeString(T.locale, {hour: '2-digit', minute: '2-digit'});
      const GREEN = '#34C759', BLUE = '#4F8CFF', AMBER = '#FF9F0A', RED = '#FF453A', GREY = '#9AA3AF', DIM = '#5B6270';
      const chip = (i, text, color) => `<span style="display:inline-flex;align-items:center;gap:6px;padding:6px 11px;border-radius:999px;background:${hex(color, .14)};color:${color};font-size:12px;font-weight:500;white-space:nowrap;flex:none">${icon(i, 15, color)}${text}</span>`;
      const cell = (label, value, sub, color) => `<div style="padding:10px 12px;border-radius:12px;background:rgba(255,255,255,.03);min-width:0">
        <div style="font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--secondary-text-color);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${label}</div>
        <div style="font-size:15px;font-weight:600;margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:${color || 'var(--primary-text-color)'}">${value}</div>
        ${sub ? `<div style="font-size:11.5px;color:var(--secondary-text-color);margin-top:1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${sub}</div>` : ''}
      </div>`;

      // Header: name, model and an overall status chip.
      const online = S(E.online) === 'on';
      const stale = S(E.stale) === 'on';
      const where = S(E.tracker);
      const z = where === 'home' ? [T.home, GREEN, 'mdi:home']
        : where === 'not_home' ? [T.away, AMBER, 'mdi:map-marker-path']
        : !ok(where) ? [T.unknownPos, DIM, 'mdi:map-marker-question']
        : [where, BLUE, 'mdi:map-marker'];
      const status = !online ? [T.offline, DIM, 'mdi:signal-off'] : stale ? [T.oldPos, AMBER, 'mdi:map-marker-alert'] : z;
      const pic = A(E.person, 'entity_picture');
      const avatar = pic ? `<img src="${pic}" alt="" style="width:44px;height:44px;border-radius:13px;object-fit:cover;display:block;flex:none">`
        : `<div style="width:44px;height:44px;border-radius:13px;background:${hex(status[1], .16)};display:flex;align-items:center;justify-content:center;flex:none">${icon('mdi:watch-variant', 24, status[1])}</div>`;

      // Battery: the server's low flag (Connect) or below 20 %.
      const level = num(E.battery);
      const low = S(E.battery_low) === 'on' || (level !== null && level < 20);
      const step = level === null ? null : Math.min(90, Math.max(10, Math.round(level / 10) * 10));
      const batteryIcon = level === null ? 'mdi:battery-unknown' : level >= 95 ? 'mdi:battery' : `mdi:battery-${step}`;
      const batteryColor = level === null ? GREY : low ? RED : level < 40 ? AMBER : GREEN;

      // Location: zone, age of the fix, speed when moving.
      const speed = parseFloat(A(E.tracker, 'speed_kmh'));
      const fixSub = [ok(S(E.last_fix)) ? t(T.fixed, {ago: ago(S(E.last_fix))}) : '', !isNaN(speed) && speed >= 3 ? t(T.speed, {n: fmt(speed)}) : ''].filter(Boolean).join(' · ');

      // Network: GSM signal on Classic, last connection on Connect.
      const signal = num(E.signal);
      const quality = signal === null ? '' : signal >= 75 ? T.excellent : signal >= 50 ? T.good : signal >= 25 ? T.fair : T.weak;
      const networkSub = signal !== null ? t(T.gsm, {q: quality, n: fmt(signal)})
        : ok(S(E.last_connection)) ? t(T.seen, {ago: ago(S(E.last_connection))}) : '';

      // Location rate: work mode on Classic, reporting interval on Connect.
      const MODES = {realtime: [T.realtime, T.realtimeSub], normal: [T.normal, T.normalSub], power_saving: [T.saving, T.savingSub]};
      const interval = num(E.interval);
      const every = interval === null ? '—' : interval >= 3600 ? t(T.everyH, {n: fmt(interval / 3600)}) : t(T.every, {n: fmt(interval / 60)});
      const modeCell = has(E.mode) ? cell(T.mode, esc((MODES[S(E.mode)] || [ok(S(E.mode)) ? S(E.mode) : '—'])[0]), (MODES[S(E.mode)] || [])[1] || '')
        : has(E.interval) ? cell(T.locating, every, '') : '';

      // Do Not Disturb: in progress when today and now fall in a period.
      const periods = A(E.dnd, 'periods') || [];
      const now = new Date();
      const today = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'][now.getDay()];
      const hm = now.toTimeString().slice(0, 5);
      const dndOn = periods.some((p) => (p.weekdays || []).includes(today) && p.start <= hm && hm < p.end);

      const steps = num(E.steps);
      const zones = (A(E.zones, 'zones') || []).filter((x) => x.enabled !== false).map((x) => String(x.name || '').trim()).filter(Boolean);
      const sos = num(E.sos);

      // Last alert, named as Home Assistant translates it.
      const alert = states[E.alarm];
      const alertType = alert ? alert.attributes.event_type : undefined;
      const RED_ALERTS = ['sos', 'fall', 'abnormal_heart_rate'];
      const AMBER_ALERTS = ['low_battery', 'geofence_exit', 'watch_removed', 'disconnected', 'standstill'];
      const alertColor = RED_ALERTS.includes(alertType) ? RED : AMBER_ALERTS.includes(alertType) ? AMBER : alertType === 'other' ? GREY : BLUE;
      const alertName = alert && ok(alert.state) ? (hass.formatEntityAttributeValue ? hass.formatEntityAttributeValue(alert, 'event_type') : alertType) : null;

      return `
      <div style="min-width:0">
        <div style="display:flex;align-items:center;gap:12px;min-width:0">
          ${avatar}
          <div style="min-width:0;flex:1">
            <div style="font-size:16px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(T.name)}</div>
            <div style="font-size:12px;color:var(--secondary-text-color);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(T.watch)} ${esc(A(E.tracker, 'model') || '')}</div>
          </div>
          ${chip(status[2], esc(status[0]), status[1])}
        </div>
        <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-top:14px">
          ${cell(T.battery, `<span style="display:inline-flex;align-items:center;gap:4px">${icon(batteryIcon, 17, batteryColor)}${level === null ? '—' : `${fmt(level)}${T.pct}`}</span>`, low ? T.batteryLow : '', low ? RED : null)}
          ${cell(T.position, esc(z[0]), fixSub, stale ? AMBER : null)}
          ${cell(T.network, online ? T.online : T.offlineShort, networkSub, online ? GREEN : GREY)}
          ${modeCell}
          ${cell(T.steps, steps === null ? '—' : fmt(steps), steps === null ? T.noSteps : T.pedometer)}
          ${!has(E.dnd) ? '' : cell(T.dnd, dndOn ? T.dndOn : periods.length ? plural(T.periods, periods.length) : T.noDnd, dndOn ? T.dndOnSub : '', dndOn ? AMBER : null)}
          ${!(has(E.zones) || has(E.sos)) ? '' : cell(T.safety, plural(T.zones, zones.length), [zones.map(esc).join(', '), sos !== null ? t(T.sosN, {n: fmt(sos)}) : ''].filter(Boolean).join(' · '))}
          ${!alert ? '' : cell(T.lastAlert, alertName ? esc(alertName) : T.none, alertName ? `${ago(alert.state)} · ${hhmm(alert.state)}` : T.sinceStart, alertName ? alertColor : null)}
        </div>
      </div>`;
      ]]]
  grid_options:
    columns: 12
    rows: auto
- type: custom:button-card
  template: savefamily_action
  variables:
    label: Locate
    icon: mdi:crosshairs-gps
    color: '#4F8CFF'
  tap_action:
    action: perform-action
    perform_action: button.press
    target:
      entity_id: button.alex_refresh_location
  grid_options:
    columns: 6
    rows: 1
- type: custom:button-card
  template: savefamily_action
  variables:
    label: Ring
    icon: mdi:bell-ring-outline
    color: '#FF9F0A'
  tap_action:
    action: perform-action
    perform_action: button.press
    target:
      entity_id: button.alex_find_watch
    confirmation:
      text: Ring Alex's watch?
  grid_options:
    columns: 6
    rows: 1
- type: custom:button-card
  template: savefamily_action
  variables:
    label: Take a photo
    icon: mdi:camera-outline
    color: '#34C759'
  tap_action:
    action: perform-action
    perform_action: button.press
    target:
      entity_id: button.alex_take_photo
  grid_options:
    columns: 6
    rows: 1
- type: custom:button-card
  template: savefamily_action
  variables:
    label: Restart
    icon: mdi:restart
    color: '#FF453A'
  tap_action:
    action: perform-action
    perform_action: button.press
    target:
      entity_id: button.alex_restart
    confirmation:
      text: Restart Alex's watch?
  grid_options:
    columns: 6
    rows: 1
- type: picture-entity
  entity: image.alex_latest_photo
  name: Latest photo from the watch
  show_state: false
  show_name: true
  tap_action:
    action: more-info
  grid_options:
    columns: 12
    rows: auto
```

### Classic watches: work mode

Classic watches can also change their work mode from the dashboard. Add this card to the section:

```yaml
type: tile
entity: select.alex_work_mode
name: Work mode
icon: mdi:map-clock-outline
features:
  - type: select-options
features_position: bottom
grid_options:
  columns: 12
  rows: 2
```

---

# Exemple de tableau de bord

[English version](#dashboard-example)

![Exemple de carte dashboard](images/dashboard-card-fr.png)

Une section pour une [vue en sections](https://www.home-assistant.io/dashboards/sections/) qui affiche une montre :

- une carte d'état : position, batterie, réseau, fréquence de localisation, pas, Ne pas déranger, zones de sécurité et dernière alerte ;
- quatre boutons : localiser, faire sonner, prendre une photo, redémarrer ;
- la dernière photo de la montre.

La carte fonctionne avec les montres Classic et Connect. Une ligne dont l'entité n'existe pas sur la montre est masquée : le signal GSM et le mode de fonctionnement sur Connect, par exemple.

## Prérequis

- Home Assistant 2024.11 ou plus récent.
- [button-card](https://github.com/custom-cards/button-card), installée depuis HACS (Frontend).

## Mise en place

1. Ouvrir le tableau de bord, cliquer sur le crayon, puis **⋮ → Éditeur de configuration brute**.
2. Ajouter les deux modèles ci-dessous au premier niveau de la configuration, à côté de `views:`. Si le tableau de bord a déjà `button_card_templates:`, ajouter seulement les deux entrées dessous.
3. Enregistrer, puis dans une vue en sections ajouter une section, ouvrir **⋮ → Modifier en YAML** et coller la section ci-dessous.
4. Remplacer partout `alex` par le nom des entités de votre montre (par exemple `sensor.alex_batterie` devient `sensor.sam_batterie`), et `Alex` par le prénom de l'enfant : dans le titre, dans `"name"` et dans les deux confirmations.

Les identifiants d'entités dépendent de la langue de Home Assistant au moment où l'intégration a été ajoutée. Cette version utilise les identifiants français ; la [version anglaise](#dashboard-example) utilise les identifiants anglais. Vérifiez les vôtres dans **Paramètres → Appareils et services → SaveFamily**.

Facultatif : créer une entité `person.alex` avec une photo pour l'afficher à la place de l'icône de montre.

### Modèles

```yaml
button_card_templates:
  savefamily_base:
    show_name: false
    show_icon: false
    show_state: false
    show_label: false
    tap_action:
      action: more-info
    hold_action:
      action: none
    styles:
      card:
      - padding: 16px
      - overflow: hidden
      - box-shadow: none
      grid:
      - grid-template-areas: '"c"'
      - grid-template-columns: 1fr
      custom_fields:
        c:
        - width: 100%
        - text-align: left
  savefamily_action:
    template: savefamily_base
    styles:
      card:
      - padding: 0 12px
      - height: 100%
      grid:
      - height: 100%
      custom_fields:
        c:
        - height: 100%
    custom_fields:
      c: |-
        [[[
        const hex = (c, a) => { const n = parseInt(c.slice(1), 16); return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`; };
        const c = variables.color || '#4F8CFF';
        return `<div style="display:flex;align-items:center;gap:10px;min-width:0;height:100%">
          <div style="width:32px;height:32px;border-radius:10px;background:${hex(c, .16)};display:flex;align-items:center;justify-content:center;flex:none">
            <ha-icon icon="${variables.icon}" style="margin:0;--mdc-icon-size:18px;width:18px;height:18px;color:${c};display:flex"></ha-icon></div>
          <div style="font-size:13px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${variables.label}</div>
        </div>`;
        ]]]
```

### Section

```yaml
type: grid
cards:
- type: heading
  heading: Alex · montre
  icon: mdi:watch-variant
  heading_style: title
- type: custom:button-card
  template: savefamily_base
  entity: device_tracker.alex_localisation
  triggers_update:
  - device_tracker.alex_localisation
  - binary_sensor.alex_en_ligne
  - binary_sensor.alex_position_obsolete
  - binary_sensor.alex_batterie_faible
  - sensor.alex_batterie
  - sensor.alex_derniere_position
  - sensor.alex_derniere_connexion
  - sensor.alex_signal_gsm
  - select.alex_mode_de_fonctionnement
  - sensor.alex_intervalle_de_localisation
  - sensor.alex_pas
  - sensor.alex_programme_ne_pas_deranger
  - sensor.alex_zones_de_securite
  - sensor.alex_numeros_sos
  - event.alex_alarme
  - person.alex
  custom_fields:
    c: |-
      [[[
      // Entités de la montre : remplacez alex par le nom des vôtres.
      const E = {
        "tracker": "device_tracker.alex_localisation",
        "online": "binary_sensor.alex_en_ligne",
        "stale": "binary_sensor.alex_position_obsolete",
        "battery_low": "binary_sensor.alex_batterie_faible",
        "battery": "sensor.alex_batterie",
        "last_fix": "sensor.alex_derniere_position",
        "last_connection": "sensor.alex_derniere_connexion",
        "signal": "sensor.alex_signal_gsm",
        "mode": "select.alex_mode_de_fonctionnement",
        "interval": "sensor.alex_intervalle_de_localisation",
        "steps": "sensor.alex_pas",
        "dnd": "sensor.alex_programme_ne_pas_deranger",
        "zones": "sensor.alex_zones_de_securite",
        "sos": "sensor.alex_numeros_sos",
        "alarm": "event.alex_alarme",
        "person": "person.alex"
      };
      const T = {"locale": "fr-FR", "pct": " %", "name": "Alex", "watch": "Montre SaveFamily", "home": "À la maison", "away": "En déplacement", "unknownPos": "Position inconnue", "offline": "Montre hors ligne", "oldPos": "Position ancienne", "now": "à l'instant", "min": "il y a {n} min", "h": "il y a {n} h", "d": "il y a {n} j", "battery": "Batterie", "batteryLow": "Batterie faible", "position": "Position", "fixed": "relevée {ago}", "speed": "à {n} km/h", "network": "Réseau", "online": "En ligne", "offlineShort": "Hors ligne", "gsm": "Signal GSM {q} ({n})", "excellent": "excellent", "good": "bon", "fair": "moyen", "weak": "faible", "seen": "vue {ago}", "mode": "Mode", "locating": "Localisation", "every": "toutes les {n} min", "everyH": "toutes les {n} h", "realtime": "Temps réel", "realtimeSub": "position chaque minute", "normal": "Normal", "normalSub": "position toutes les 10 min", "saving": "Économie d'énergie", "savingSub": "position chaque heure", "steps": "Pas aujourd'hui", "noSteps": "Podomètre sans donnée", "pedometer": "Podomètre de la montre", "dnd": "Ne pas déranger", "dndOn": "En cours", "dndOnSub": "La montre est silencieuse", "periods": ["{n} plage", "{n} plages"], "noDnd": "Aucun programme", "safety": "Sécurité", "zones": ["{n} zone", "{n} zones"], "sosN": "{n} n° SOS", "lastAlert": "Dernière alerte", "none": "Aucune", "sinceStart": "depuis le démarrage"};
      const S = (id) => states[id] ? states[id].state : undefined;
      const A = (id, a) => states[id] ? states[id].attributes[a] : undefined;
      // Entities a watch does not have (GSM signal on Connect, work mode...) hide their line.
      const has = (id) => !!states[id];
      const ok = (x) => x !== undefined && x !== null && !['unknown', 'unavailable', 'none', ''].includes(String(x).toLowerCase());
      const num = (id) => { const x = parseFloat(S(id)); return isNaN(x) ? null : x; };
      const fmt = (x, d = 0) => x === null || x === undefined || isNaN(x) ? '—' : Number(x).toLocaleString(T.locale, {minimumFractionDigits: d, maximumFractionDigits: d});
      const t = (s, v = {}) => s.replace(/\{(\w+)\}/g, (_, k) => v[k]);
      const plural = (forms, n) => t(forms[n > 1 ? 1 : 0], {n});
      const hex = (c, a) => { const n = parseInt(c.slice(1), 16); return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`; };
      const icon = (i, size, color) => `<ha-icon icon="${i}" style="margin:0;--mdc-icon-size:${size}px;width:${size}px;height:${size}px;color:${color || 'currentColor'};display:flex;flex:none"></ha-icon>`;
      const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
      const ago = (time) => { const m = Math.max(0, Math.round((Date.now() - new Date(time)) / 60000)); if (!ok(time) || isNaN(m)) return '';
        return m < 1 ? T.now : m < 60 ? t(T.min, {n: m}) : m < 1440 ? t(T.h, {n: Math.floor(m / 60)}) : t(T.d, {n: Math.floor(m / 1440)}); };
      const hhmm = (time) => new Date(time).toLocaleTimeString(T.locale, {hour: '2-digit', minute: '2-digit'});
      const GREEN = '#34C759', BLUE = '#4F8CFF', AMBER = '#FF9F0A', RED = '#FF453A', GREY = '#9AA3AF', DIM = '#5B6270';
      const chip = (i, text, color) => `<span style="display:inline-flex;align-items:center;gap:6px;padding:6px 11px;border-radius:999px;background:${hex(color, .14)};color:${color};font-size:12px;font-weight:500;white-space:nowrap;flex:none">${icon(i, 15, color)}${text}</span>`;
      const cell = (label, value, sub, color) => `<div style="padding:10px 12px;border-radius:12px;background:rgba(255,255,255,.03);min-width:0">
        <div style="font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--secondary-text-color);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${label}</div>
        <div style="font-size:15px;font-weight:600;margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:${color || 'var(--primary-text-color)'}">${value}</div>
        ${sub ? `<div style="font-size:11.5px;color:var(--secondary-text-color);margin-top:1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${sub}</div>` : ''}
      </div>`;

      // Header: name, model and an overall status chip.
      const online = S(E.online) === 'on';
      const stale = S(E.stale) === 'on';
      const where = S(E.tracker);
      const z = where === 'home' ? [T.home, GREEN, 'mdi:home']
        : where === 'not_home' ? [T.away, AMBER, 'mdi:map-marker-path']
        : !ok(where) ? [T.unknownPos, DIM, 'mdi:map-marker-question']
        : [where, BLUE, 'mdi:map-marker'];
      const status = !online ? [T.offline, DIM, 'mdi:signal-off'] : stale ? [T.oldPos, AMBER, 'mdi:map-marker-alert'] : z;
      const pic = A(E.person, 'entity_picture');
      const avatar = pic ? `<img src="${pic}" alt="" style="width:44px;height:44px;border-radius:13px;object-fit:cover;display:block;flex:none">`
        : `<div style="width:44px;height:44px;border-radius:13px;background:${hex(status[1], .16)};display:flex;align-items:center;justify-content:center;flex:none">${icon('mdi:watch-variant', 24, status[1])}</div>`;

      // Battery: the server's low flag (Connect) or below 20 %.
      const level = num(E.battery);
      const low = S(E.battery_low) === 'on' || (level !== null && level < 20);
      const step = level === null ? null : Math.min(90, Math.max(10, Math.round(level / 10) * 10));
      const batteryIcon = level === null ? 'mdi:battery-unknown' : level >= 95 ? 'mdi:battery' : `mdi:battery-${step}`;
      const batteryColor = level === null ? GREY : low ? RED : level < 40 ? AMBER : GREEN;

      // Location: zone, age of the fix, speed when moving.
      const speed = parseFloat(A(E.tracker, 'speed_kmh'));
      const fixSub = [ok(S(E.last_fix)) ? t(T.fixed, {ago: ago(S(E.last_fix))}) : '', !isNaN(speed) && speed >= 3 ? t(T.speed, {n: fmt(speed)}) : ''].filter(Boolean).join(' · ');

      // Network: GSM signal on Classic, last connection on Connect.
      const signal = num(E.signal);
      const quality = signal === null ? '' : signal >= 75 ? T.excellent : signal >= 50 ? T.good : signal >= 25 ? T.fair : T.weak;
      const networkSub = signal !== null ? t(T.gsm, {q: quality, n: fmt(signal)})
        : ok(S(E.last_connection)) ? t(T.seen, {ago: ago(S(E.last_connection))}) : '';

      // Location rate: work mode on Classic, reporting interval on Connect.
      const MODES = {realtime: [T.realtime, T.realtimeSub], normal: [T.normal, T.normalSub], power_saving: [T.saving, T.savingSub]};
      const interval = num(E.interval);
      const every = interval === null ? '—' : interval >= 3600 ? t(T.everyH, {n: fmt(interval / 3600)}) : t(T.every, {n: fmt(interval / 60)});
      const modeCell = has(E.mode) ? cell(T.mode, esc((MODES[S(E.mode)] || [ok(S(E.mode)) ? S(E.mode) : '—'])[0]), (MODES[S(E.mode)] || [])[1] || '')
        : has(E.interval) ? cell(T.locating, every, '') : '';

      // Do Not Disturb: in progress when today and now fall in a period.
      const periods = A(E.dnd, 'periods') || [];
      const now = new Date();
      const today = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'][now.getDay()];
      const hm = now.toTimeString().slice(0, 5);
      const dndOn = periods.some((p) => (p.weekdays || []).includes(today) && p.start <= hm && hm < p.end);

      const steps = num(E.steps);
      const zones = (A(E.zones, 'zones') || []).filter((x) => x.enabled !== false).map((x) => String(x.name || '').trim()).filter(Boolean);
      const sos = num(E.sos);

      // Last alert, named as Home Assistant translates it.
      const alert = states[E.alarm];
      const alertType = alert ? alert.attributes.event_type : undefined;
      const RED_ALERTS = ['sos', 'fall', 'abnormal_heart_rate'];
      const AMBER_ALERTS = ['low_battery', 'geofence_exit', 'watch_removed', 'disconnected', 'standstill'];
      const alertColor = RED_ALERTS.includes(alertType) ? RED : AMBER_ALERTS.includes(alertType) ? AMBER : alertType === 'other' ? GREY : BLUE;
      const alertName = alert && ok(alert.state) ? (hass.formatEntityAttributeValue ? hass.formatEntityAttributeValue(alert, 'event_type') : alertType) : null;

      return `
      <div style="min-width:0">
        <div style="display:flex;align-items:center;gap:12px;min-width:0">
          ${avatar}
          <div style="min-width:0;flex:1">
            <div style="font-size:16px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(T.name)}</div>
            <div style="font-size:12px;color:var(--secondary-text-color);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(T.watch)} ${esc(A(E.tracker, 'model') || '')}</div>
          </div>
          ${chip(status[2], esc(status[0]), status[1])}
        </div>
        <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-top:14px">
          ${cell(T.battery, `<span style="display:inline-flex;align-items:center;gap:4px">${icon(batteryIcon, 17, batteryColor)}${level === null ? '—' : `${fmt(level)}${T.pct}`}</span>`, low ? T.batteryLow : '', low ? RED : null)}
          ${cell(T.position, esc(z[0]), fixSub, stale ? AMBER : null)}
          ${cell(T.network, online ? T.online : T.offlineShort, networkSub, online ? GREEN : GREY)}
          ${modeCell}
          ${cell(T.steps, steps === null ? '—' : fmt(steps), steps === null ? T.noSteps : T.pedometer)}
          ${!has(E.dnd) ? '' : cell(T.dnd, dndOn ? T.dndOn : periods.length ? plural(T.periods, periods.length) : T.noDnd, dndOn ? T.dndOnSub : '', dndOn ? AMBER : null)}
          ${!(has(E.zones) || has(E.sos)) ? '' : cell(T.safety, plural(T.zones, zones.length), [zones.map(esc).join(', '), sos !== null ? t(T.sosN, {n: fmt(sos)}) : ''].filter(Boolean).join(' · '))}
          ${!alert ? '' : cell(T.lastAlert, alertName ? esc(alertName) : T.none, alertName ? `${ago(alert.state)} · ${hhmm(alert.state)}` : T.sinceStart, alertName ? alertColor : null)}
        </div>
      </div>`;
      ]]]
  grid_options:
    columns: 12
    rows: auto
- type: custom:button-card
  template: savefamily_action
  variables:
    label: Localiser
    icon: mdi:crosshairs-gps
    color: '#4F8CFF'
  tap_action:
    action: perform-action
    perform_action: button.press
    target:
      entity_id: button.alex_rafraichir_la_position
  grid_options:
    columns: 6
    rows: 1
- type: custom:button-card
  template: savefamily_action
  variables:
    label: Faire sonner
    icon: mdi:bell-ring-outline
    color: '#FF9F0A'
  tap_action:
    action: perform-action
    perform_action: button.press
    target:
      entity_id: button.alex_faire_sonner_la_montre
    confirmation:
      text: Faire sonner la montre d'Alex ?
  grid_options:
    columns: 6
    rows: 1
- type: custom:button-card
  template: savefamily_action
  variables:
    label: Prendre une photo
    icon: mdi:camera-outline
    color: '#34C759'
  tap_action:
    action: perform-action
    perform_action: button.press
    target:
      entity_id: button.alex_prendre_une_photo
  grid_options:
    columns: 6
    rows: 1
- type: custom:button-card
  template: savefamily_action
  variables:
    label: Redémarrer
    icon: mdi:restart
    color: '#FF453A'
  tap_action:
    action: perform-action
    perform_action: button.press
    target:
      entity_id: button.alex_redemarrer
    confirmation:
      text: Redémarrer la montre d'Alex ?
  grid_options:
    columns: 6
    rows: 1
- type: picture-entity
  entity: image.alex_derniere_photo
  name: Dernière photo de la montre
  show_state: false
  show_name: true
  tap_action:
    action: more-info
  grid_options:
    columns: 12
    rows: auto
```

### Montres Classic : mode de fonctionnement

Les montres Classic peuvent aussi changer de mode de fonctionnement depuis le tableau de bord. Ajouter cette carte à la section :

```yaml
type: tile
entity: select.alex_mode_de_fonctionnement
name: Mode de fonctionnement
icon: mdi:map-clock-outline
features:
  - type: select-options
features_position: bottom
grid_options:
  columns: 12
  rows: 2
```
