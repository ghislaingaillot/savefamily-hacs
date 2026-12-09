# SaveFamily Connect backend

*[Français ci-dessous](#backend-savefamily-connect)*

## Classic and Connect

SaveFamily runs two separate platforms, each with its own app:

| | Classic | Connect |
|---|---|---|
| App | SaveFamily Classic (`com.tgelec.savefamily`) | SaveFamily Connect (`com.savefamily.app`, Grupo SaveFamily SL) |
| Backend | LinksField/tgelec, `*.myaqsh.com` | `https://api-platform.pro.savefamily.app/gateway/api` |
| Protocol | Mutual TLS, AES-CBC envelope, signed form parameters | Plain JSON over HTTPS |
| Login | Account + password, per region | Email + password, then a code sent by email |

A watch belongs to one platform only. A Connect watch cannot be reached through the Classic client: every `myaqsh.com` region rejects the account, and the Classic app itself says the watch works with the newer app. That is why the config flow starts by asking which app the watch uses.

## How the Connect API was mapped

The Connect app is written in Flutter (Dart compiled ahead of time in `libapp.so`), with no certificate pinning, no mutual TLS and no bundled client certificate. The endpoint paths come from the strings in the app binary and from the JavaScript of the SaveFamily web portal (`portal.savefamily.app`), which calls the same API. Every request below was then checked live against a real account and watch.

## Authentication

1. `POST /auth/login` with `{email, password}` returns a short-lived 2FA session `token` and the `availableMethods` (on the account tested: `EMAIL`, the default).
2. `POST /auth/2fa/request-code` with `{token, methodType}` emails a code. The response body is a bare `OK`, not JSON.
3. `POST /auth/twofa/login` with `{token, code, methodType, platform: "web", rememberMe: true}` returns `{accessToken, refreshToken, tokenType, expiresIn, sessionExpiresAt}`. `platform` must be lowercase `web`; `WEB` is rejected with 403.
4. Authenticated requests send the access token as the `token` cookie. The gateway ignores an `Authorization: Bearer` header on its own; the integration sends both.
5. `POST /auth/refresh` with the JSON body `{refreshToken}` returns the same shape as step 3. Without that body the server answers 500.

The access token lasts 15 minutes (`expiresIn: 900`). The refresh token is **rotated on every refresh**, each time with a new 30-day window. So after one login with the emailed code, the integration keeps the session alive indefinitely, as long as Home Assistant keeps polling and stores each new refresh token. If Home Assistant is off for more than 30 days, or the refresh token is rejected, the entry asks to reauthenticate: password, then a new emailed code. The server answers a rejected refresh token with HTTP 401; the integration treats any 4xx other than 408 and 429 the same way. The server does not invalidate a refresh token when it rotates it: in tests, a token already used still refreshed 10 minutes after the rotation, and reusing it did not end the session. A token that had never been used was refused a few minutes after a newer one had been issued from an older token, so the integration always stores the newest one at once. A refresh and the storage of its new token run together and are not interrupted by an unload or a shutdown, which wait for them.

The account API key feature (`/users/{id}/api-key`) is reserved for admin roles; a normal family account gets 401, so it cannot replace the login above.

## Data

- `GET /devices/` returns `{total, items, page, pages}`; `?page=N` selects a page, and the integration reads them all. Each item has `id` (UUID, used in other paths), `identificator` (the number shown in the app), `imei`, `battery`, `carrierName` (the child's name), `type` (model, e.g. `savewatch-2`), `protocol`, `lastConnection` (epoch ms), plus `settings`, `capabilities` and `flags`. `flags` holds `isDisconnect`, `isBatteryLow` and `isInOrOut` (`in` or `out` of the safe zones); `settings.soundMode` is `VIBRATION_AND_RINGING`, `RINGING`, `VIBRATION` or `SILENCE`.
- `GET /devices/{id}/positions/latest` returns `{item}` with `latitude`, `longitude`, `hpe` (accuracy in metres), `steps`, `type` (`GPS`, `WIFI`, …), `positionDate` (epoch ms), `address`, and `networks` (nearby Wi-Fi SSIDs and BSSIDs).
- `GET /devices/{id}/positions?limit=N` returns the position history, paginated (not used yet).
- `wss://api-platform.pro.savefamily.app/websocket` pushes live updates (not used yet; the integration polls).

### Alerts, settings, photos and commands

These endpoints come from the source maps that the web portal publishes next to its JavaScript (`portal.savefamily.app/<chunk>.js.map`, with the TypeScript sources): the REST repositories give the paths, and the in-memory repositories the portal uses for its own tests give the shape of each answer. Each one still needs checking against a live account; the integration reads them defensively and keeps the previous value when one fails.

- List requests take `pageSize`, `page`, and `orderBy`, a base64 JSON array such as `[{"field":"createdAt","sortDirection":"desc"}]`. Lists answer `{total, items, page, pages}`, single objects `{item}`.
- `device.capabilities` says what the watch can do: `commands: {enabled, types}` lists the commands it accepts, and `doNotDisturbs`, `camera`, `alerts`, `heartbeats`... are each `{enabled, ...}`. `device.settings` holds `frequency` (location interval, seconds), `soundMode`, `alerts` and more.
- `GET /alerts` (what the portal uses: `page=1`, `pageSize=10`, `createdAt` `DESC`) lists the account's alerts `{id, deviceIdentificator, type, createdAt, geofenceAlert?: {isInOrOut, geofenceId, name}}`. `GET /devices/identificator/{identificator}/alerts` answered 400 to `pageSize` + `orderBy` on a real watch; the integration tries the portal's request first and falls back to other forms on a 400. Types: `sos`, `falldown`, `lowBattery`, `geofenceIn`, `geofenceOut`, `disconnect`, `braceletRemoved`, `standstill`, `abnormalHeartRate`, `reconnect`, `movement`.
- `GET /devices/{id}/geofences`: safe zones `{id, name, latitude, longitude, radius, enable, isActive}`.
- `GET /devices/{id}/contact-lists`: lists `{type, contacts: [{name, phone}]}`; `type` is `white` (allowed callers), `secondary` or `emergency` (the SOS numbers).
- `GET /devices/identificator/{identificator}/do-not-disturbs`: `{item: {periods: [{start, end, week, enabled}]}}`; `week` is a 7-character bitmap starting on **Monday** (Classic starts on Sunday); times may drop the leading zero (`8:15`). Written with `PUT` and `{periods}`.
- `GET /devices/identificator/{identificator}/photos`: photos `{id, fileId, fileName, contentType, imgType, createdAt}`; `/photos/files` returns the same with the image embedded in `file.file`, a serialized Node Buffer `{type: "Buffer", data: [...]}`.
- `POST /commands` with `{device: <identificator>, command, data}` sends a command. The integration uses `POSITION_REQUEST`, `FIND_DEVICE`, `REQUEST_PHOTO`, `RESTART`, `SHUTDOWN`, and `SPY_CALL` or `CALL` with `data: {phone_number}`; the watch must list the command in `capabilities.commands.types`. The gateway answers 403 while the watch is switched off (seen on a real watch: 403, then 200 once it was back on); the integration reports it as an offline watch, not as a session error. When the device list also flags the watch as disconnected, the integration shows the same offline notification as Classic, and removes it once the server reports the watch connected again.
- Also available, not used yet: `/devices/identificator/{identificator}/steps`, `/heartbeats`, `/oxygens`, `/call-histories`, `/positions`.

## In the integration

- `custom_components/savefamily/connect/client.py` implements the steps above and maps devices and positions to the same `SaveFamilyWatch` / `SaveFamilyWatchState` dataclasses as Classic, so the device tracker, battery, steps, last fix, stale-location and online entities work unchanged. The online entity follows `flags.isDisconnect` when the server sends it, and otherwise counts `lastConnection`, so a watch that stays connected without a new position is not reported offline. The battery low, in safe zone, last connection, location interval and sound mode entities read the device list too. The watch's device id is its `identificator`.
- The config entry stores the email, `backend: connect` and the current refresh token. **The password is not stored**; the setup form keeps it in memory only so that "Send me a new code" can request another code if the first one expires. The entry data is updated on every token rotation, so Connect entries do not reload when their data changes.
- A 401/403 on the device list triggers one token refresh and, if it persists, a reauthentication. A 401/403 on one watch's position does not: that watch keeps its last known state and the others still update.
- `networks`, `address` and `message` are dropped from positions before they reach Home Assistant, so nearby Wi-Fi networks never end up in entity attributes or the recorder. A latest position that is missing, has no coordinates or is at (0, 0) keeps the previous one, as on Classic.
- Connect watches also get the alarm event (alerts, polled with the position; alerts already there at startup are not replayed). Alerts have no increasing id: the integration tells them apart by creation time, type and rank among identical alerts, so two alerts of the same millisecond both fire and an alert listed late still fires once, the SOS numbers, safe zones and Do Not Disturb sensors and the latest photo (read every 30 minutes like Classic settings), and a button for each command the watch lists in its capabilities. The Do Not Disturb sensor and the photo exist only on watches whose `doNotDisturbs` or `camera` capability is enabled. The call back action sends `SPY_CALL`, or `CALL` on watches without it.
- Not on Connect yet: the work mode select (the portal writes `settings.frequency` through a bulk CSV upload), the GSM signal, and the set SOS numbers, set Do Not Disturb and position history actions. These actions answer with a clear "not supported on SaveFamily Connect" error. An action whose target reaches Connect watches only through an area, floor or label skips them; naming a Connect watch, or reaching only Connect watches, gives that error.

## Not done yet

- Writing SOS contacts, Do Not Disturb periods and the location interval, and the position history action.
- WebSocket push instead of polling.
- Requesting a fresh position from the watch.

---

# Backend SaveFamily Connect

## Classic et Connect

SaveFamily exploite deux plateformes distinctes, chacune avec son application :

| | Classic | Connect |
|---|---|---|
| Application | SaveFamily Classic (`com.tgelec.savefamily`) | SaveFamily Connect (`com.savefamily.app`, Grupo SaveFamily SL) |
| Backend | LinksField/tgelec, `*.myaqsh.com` | `https://api-platform.pro.savefamily.app/gateway/api` |
| Protocole | TLS mutuel, enveloppe AES-CBC, paramètres de formulaire signés | JSON simple sur HTTPS |
| Connexion | Compte + mot de passe, par région | Email + mot de passe, puis un code envoyé par email |

Une montre n'appartient qu'à une seule plateforme. Une montre Connect est inaccessible au client Classic : toutes les régions `myaqsh.com` refusent le compte, et l'application Classic indique elle-même que la montre fonctionne avec la nouvelle application. C'est pourquoi la configuration commence par demander quelle application utilise la montre.

## Comment l'API Connect a été cartographiée

L'application Connect est écrite en Flutter (Dart compilé à l'avance dans `libapp.so`), sans épinglage de certificat, sans TLS mutuel et sans certificat client embarqué. Les chemins des points d'accès proviennent des chaînes du binaire de l'application et du JavaScript du portail web SaveFamily (`portal.savefamily.app`), qui appelle la même API. Chaque requête ci-dessous a ensuite été vérifiée en direct avec un vrai compte et une vraie montre.

## Authentification

1. `POST /auth/login` avec `{email, password}` renvoie un `token` de session 2FA de courte durée et les `availableMethods` (sur le compte testé : `EMAIL`, par défaut).
2. `POST /auth/2fa/request-code` avec `{token, methodType}` envoie un code par email. Le corps de la réponse est un simple `OK`, pas du JSON.
3. `POST /auth/twofa/login` avec `{token, code, methodType, platform: "web", rememberMe: true}` renvoie `{accessToken, refreshToken, tokenType, expiresIn, sessionExpiresAt}`. `platform` doit être `web` en minuscules ; `WEB` est refusé avec une 403.
4. Les requêtes authentifiées envoient le jeton d'accès dans le cookie `token`. La passerelle ignore un en-tête `Authorization: Bearer` seul ; l'intégration envoie les deux.
5. `POST /auth/refresh` avec le corps JSON `{refreshToken}` renvoie la même forme qu'à l'étape 3. Sans ce corps, le serveur répond 500.

Le jeton d'accès dure 15 minutes (`expiresIn: 900`). Le jeton de rafraîchissement **change à chaque rafraîchissement**, avec à chaque fois une nouvelle fenêtre de 30 jours. Après une seule connexion avec le code reçu par email, l'intégration maintient donc la session indéfiniment, tant que Home Assistant continue d'interroger le serveur et conserve chaque nouveau jeton. Si Home Assistant reste éteint plus de 30 jours, ou si le jeton est refusé, l'entrée demande une nouvelle authentification : mot de passe, puis un nouveau code par email. Le serveur répond à un jeton refusé par une HTTP 401 ; l'intégration traite de même toute 4xx autre que 408 et 429. Le serveur n'invalide pas un jeton quand il le renouvelle : lors des tests, un jeton déjà utilisé fonctionnait encore 10 minutes après le renouvellement, et le réutiliser ne mettait pas fin à la session. Un jeton jamais utilisé a été refusé quelques minutes après qu'un jeton plus récent a été émis à partir d'un plus ancien : l'intégration enregistre donc toujours le plus récent immédiatement. Un rafraîchissement et l'enregistrement de son nouveau jeton s'exécutent ensemble et ne sont pas interrompus par un déchargement ou un arrêt, qui les attendent.

La fonction de clé d'API du compte (`/users/{id}/api-key`) est réservée aux rôles administrateurs ; un compte familial normal reçoit une 401, elle ne peut donc pas remplacer la connexion ci-dessus.

## Données

- `GET /devices/` renvoie `{total, items, page, pages}` ; `?page=N` choisit une page, et l'intégration les lit toutes. Chaque élément contient `id` (UUID, utilisé dans les autres chemins), `identificator` (le numéro affiché dans l'application), `imei`, `battery`, `carrierName` (le prénom de l'enfant), `type` (modèle, par ex. `savewatch-2`), `protocol`, `lastConnection` (epoch en ms), ainsi que `settings`, `capabilities` et `flags`. `flags` contient `isDisconnect`, `isBatteryLow` et `isInOrOut` (`in` ou `out` des zones de sécurité) ; `settings.soundMode` vaut `VIBRATION_AND_RINGING`, `RINGING`, `VIBRATION` ou `SILENCE`.
- `GET /devices/{id}/positions/latest` renvoie `{item}` avec `latitude`, `longitude`, `hpe` (précision en mètres), `steps`, `type` (`GPS`, `WIFI`, …), `positionDate` (epoch en ms), `address` et `networks` (SSID et BSSID des réseaux Wi-Fi proches).
- `GET /devices/{id}/positions?limit=N` renvoie l'historique des positions, paginé (pas encore utilisé).
- `wss://api-platform.pro.savefamily.app/websocket` pousse les mises à jour en direct (pas encore utilisé ; l'intégration interroge le serveur).

### Alertes, réglages, photos et commandes

Ces points d'accès proviennent des source maps que le portail web publie à côté de son JavaScript (`portal.savefamily.app/<chunk>.js.map`, avec les sources TypeScript) : les dépôts REST donnent les chemins, et les dépôts en mémoire que le portail utilise pour ses propres tests donnent la forme de chaque réponse. Chacun reste à vérifier sur un compte réel ; l'intégration les lit prudemment et garde la valeur précédente quand l'un d'eux échoue.

- Les requêtes de liste acceptent `pageSize`, `page` et `orderBy`, un tableau JSON en base64 comme `[{"field":"createdAt","sortDirection":"desc"}]`. Les listes répondent `{total, items, page, pages}`, les objets seuls `{item}`.
- `device.capabilities` décrit ce que sait faire la montre : `commands: {enabled, types}` liste les commandes acceptées, et `doNotDisturbs`, `camera`, `alerts`, `heartbeats`… valent chacun `{enabled, ...}`. `device.settings` contient `frequency` (intervalle de position, en secondes), `soundMode`, `alerts`, etc.
- `GET /alerts` (ce qu'utilise le portail : `page=1`, `pageSize=10`, `createdAt` `DESC`) liste les alertes du compte `{id, deviceIdentificator, type, createdAt, geofenceAlert?: {isInOrOut, geofenceId, name}}`. `GET /devices/identificator/{identificator}/alerts` a répondu 400 à `pageSize` + `orderBy` sur une vraie montre ; l'intégration essaie d'abord la requête du portail et passe à d'autres formes sur une 400. Types : `sos`, `falldown`, `lowBattery`, `geofenceIn`, `geofenceOut`, `disconnect`, `braceletRemoved`, `standstill`, `abnormalHeartRate`, `reconnect`, `movement`.
- `GET /devices/{id}/geofences` : zones de sécurité `{id, name, latitude, longitude, radius, enable, isActive}`.
- `GET /devices/{id}/contact-lists` : listes `{type, contacts: [{name, phone}]}` ; `type` vaut `white` (appelants autorisés), `secondary` ou `emergency` (les numéros SOS).
- `GET /devices/identificator/{identificator}/do-not-disturbs` : `{item: {periods: [{start, end, week, enabled}]}}` ; `week` est un masque de 7 caractères qui commence le **lundi** (Classic commence le dimanche) ; les heures peuvent perdre le zéro initial (`8:15`). Modifié par `PUT` avec `{periods}`.
- `GET /devices/identificator/{identificator}/photos` : photos `{id, fileId, fileName, contentType, imgType, createdAt}` ; `/photos/files` renvoie la même chose avec l'image intégrée dans `file.file`, un Buffer Node sérialisé `{type: "Buffer", data: [...]}`.
- `POST /commands` avec `{device: <identificator>, command, data}` envoie une commande. L'intégration utilise `POSITION_REQUEST`, `FIND_DEVICE`, `REQUEST_PHOTO`, `RESTART`, `SHUTDOWN`, et `SPY_CALL` ou `CALL` avec `data: {phone_number}` ; la montre doit lister la commande dans `capabilities.commands.types`. La passerelle répond 403 tant que la montre est éteinte (constaté sur une vraie montre : 403, puis 200 une fois rallumée) ; l'intégration le signale comme une montre hors ligne, pas comme une erreur de session. Quand la liste des appareils indique aussi la montre comme déconnectée, l'intégration affiche la même notification hors ligne que Classic, et la retire dès que le serveur indique la montre de nouveau connectée.
- Aussi disponibles, pas encore utilisés : `/devices/identificator/{identificator}/steps`, `/heartbeats`, `/oxygens`, `/call-histories`, `/positions`.

## Dans l'intégration

- `custom_components/savefamily/connect/client.py` met en œuvre les étapes ci-dessus et convertit appareils et positions vers les mêmes dataclasses `SaveFamilyWatch` / `SaveFamilyWatchState` que Classic : le suivi de position, la batterie, les pas, la dernière position, la position périmée et l'état en ligne fonctionnent sans changement. L'état en ligne suit `flags.isDisconnect` quand le serveur l'envoie, et sinon tient compte de `lastConnection` : une montre qui reste connectée sans nouvelle position n'apparaît pas hors ligne. Les entités de batterie faible, de présence dans une zone de sécurité, de dernière connexion, d'intervalle de localisation et de mode sonore lisent aussi la liste des appareils. L'identifiant de la montre est son `identificator`.
- L'entrée de configuration conserve l'email, `backend: connect` et le jeton de rafraîchissement courant. **Le mot de passe n'est pas conservé** ; le formulaire de configuration le garde seulement en mémoire pour que « M'envoyer un nouveau code » puisse demander un autre code si le premier expire. Les données de l'entrée sont mises à jour à chaque rotation du jeton ; les entrées Connect ne se rechargent donc pas quand leurs données changent.
- Une 401/403 sur la liste des appareils déclenche un rafraîchissement du jeton et, si elle persiste, une nouvelle authentification. Une 401/403 sur la position d'une montre, non : cette montre garde son dernier état connu et les autres continuent d'être mises à jour.
- `networks`, `address` et `message` sont retirés des positions avant d'arriver dans Home Assistant : les réseaux Wi-Fi proches ne se retrouvent jamais dans les attributs des entités ni dans l'historique. Une dernière position absente, sans coordonnées ou en (0, 0) garde la précédente, comme sur Classic.
- Les montres Connect disposent aussi de l'événement d'alarme (alertes, relues avec la position ; celles déjà présentes au démarrage ne sont pas rejouées). Les alertes n'ont pas d'identifiant croissant : l'intégration les distingue par leur date de création, leur type et leur rang parmi les alertes identiques. Deux alertes de la même milliseconde se déclenchent donc toutes les deux, et une alerte listée en retard se déclenche une fois, des capteurs de numéros SOS, de zones de sécurité et de Ne pas déranger et de la dernière photo (relus toutes les 30 minutes comme les réglages Classic), et d'un bouton pour chaque commande que la montre liste dans ses capacités. Le capteur Ne pas déranger et la photo n'existent que sur les montres dont la capacité `doNotDisturbs` ou `camera` est active. L'action de rappel envoie `SPY_CALL`, ou `CALL` sur les montres qui ne l'ont pas.
- Pas encore sur Connect : le choix du mode de fonctionnement (le portail écrit `settings.frequency` par un import CSV groupé), le signal GSM, et les actions de modification des numéros SOS, de Ne pas déranger et d'historique des positions. Ces actions répondent par une erreur claire « non pris en charge sur SaveFamily Connect ». Une action dont la cible n'atteint des montres Connect que par une pièce, un étage ou une étiquette les ignore ; nommer une montre Connect, ou n'atteindre que des montres Connect, donne cette erreur.

## Reste à faire

- Modifier les contacts SOS, les périodes Ne pas déranger et l'intervalle de position, et l'action d'historique des positions.
- Notifications WebSocket au lieu de l'interrogation périodique.
- Demander une nouvelle position à la montre.
