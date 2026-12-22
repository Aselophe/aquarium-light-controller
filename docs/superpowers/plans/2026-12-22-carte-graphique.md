# Carte graphique des courbes : plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Une carte Lovelace `custom:aquarium-light-card`, livrée par l'intégration, qui affiche les courbes de l'aquarium sur 24 h et permet de les régler en faisant glisser des poignées.

**Architecture:**
- L'intégration expose 4 commandes websocket (`list`, `get`, `preview`, `save`). Le calcul des courbes reste en Python : la carte reçoit des échantillons et ne fait que dessiner et manipuler des poignées.
- La logique pure de la carte (coordonnées, poignées, application d'un glissement) est dans `card-logic.js`, testée avec `node --test`. Le Web Component `aquarium-light-card.js` l'importe.
- `async_setup` sert les deux fichiers en statique et ajoute le module au frontend.

**Tech Stack:** Python / Home Assistant (websocket_api, http, frontend) ; JavaScript ES module sans dépendance (Web Components, SVG, Pointer Events) ; Node 20 (`node --test`).

**Spec:** [docs/superpowers/specs/2026-12-22-carte-graphique-design.md](../specs/2026-12-22-carte-graphique-design.md). Les références « §n » renvoient à ses sections.

## Global Constraints

- Aucune dépendance externe : `requirements: []`, pas de bibliothèque JS, pas d'étape de compilation.
- Un seul calcul des courbes, en Python. Le JS ne recalcule jamais une courbe : il dessine les `samples` reçus.
- `samples` : `{rôle: [[minute, valeur], ...]}`, 289 valeurs (minute 0, 5, …, 1440), valeurs arrondies à 0,1.
- Arrondi des glissements : heures à 5 minutes, intensités à 1 %.
- Codes d'erreur identiques à ceux de `ProfileError` (`invalid_ramp`, `invalid_siesta`, …).
- URL statique : `/aquarium_light/frontend/` (dossier `custom_components/aquarium_light/frontend/`). Module ajouté : `/aquarium_light/frontend/aquarium-light-card.js?v=2.1.0`.
- `manifest.json` : `"version": "2.1.0"`, `"after_dependencies": ["http", "frontend"]`. Pas de `dependencies` vers frontend : l'interface web n'est pas installée dans les tests.
- Zone de prise d'une poignée ≥ 24 px. Le viewBox du SVG suit la largeur réelle en pixels (ResizeObserver).
- Couleurs des rôles : white `#f2b632`, blue `#2f7dd1`, actinic `#6a4bd8`, red `#d9483b`, green `#3aa65b`, uv `#b04fd1`, moon `#8fa3c7`, autres `#888888`.
- Tests : `.venv/bin/pytest -q -p no:logging` et `node --test tests/js/`.

## Review Focus

1. **Glissement qui rend la courbe invalide** (le lever dépasse la fin de montée, la sieste sort de la journée) : l'aperçu renvoie le code d'erreur, la carte affiche le message, Enregistrer est désactivé, et rien n'est sauvegardé. Tests : `test_preview_invalid` (tâche 2) et `applyDrag` qui borne les poignées (tâche 4, `test_drag_clamps`).
2. **Aquarium supprimé, en erreur ou pas encore chargé** au moment où la carte s'affiche ou enregistre : une erreur `not_loaded`, jamais d'exception. Test `test_get_unknown_entry` (tâche 2).
3. **Rafraîchissement automatique pendant une édition non enregistrée** : la courbe en cours d'édition n'est pas écrasée. Test `test_refresh_keeps_draft` (tâche 5).
4. **Programme affiché supprimé ou renommé dans les options pendant que la carte est ouverte** : `save` d'un nom absent renvoie `unknown_program`. Test `test_save_unknown_program` (tâche 2).
5. **Supprimer le dernier point** d'une courbe en points : refusé côté JS, la courbe reste inchangée. Test `test_remove_last_point_refused` (tâche 4).

---

## File Structure

```
custom_components/aquarium_light/
  program.py            + sample_program()                       (tâche 1)
  websocket.py          commandes list / get / preview / save    (tâche 2)
  frontend_setup.py     enregistrement statique + module         (tâche 3)
  __init__.py           async_setup : websocket + frontend       (tâches 2, 3)
  frontend/card-logic.js          logique pure                   (tâche 4)
  frontend/aquarium-light-card.js Web Component                  (tâche 5)
  manifest.json                                                  (tâche 3)
tests/
  test_samples.py  test_websocket.py  test_frontend_setup.py
  js/card-logic.test.mjs  js/card-element.test.mjs
README.md                                                         (tâche 6)
```

Branche : `carte-graphique` (déjà créée, avec le spec).

---

### Task 1: Échantillonnage des courbes (`program.sample_program`)

**Files:** Modify `custom_components/aquarium_light/program.py`. Test `tests/test_samples.py`.

**Interfaces:**
- Consumes : `compile_program`, `evaluate`, `MOON_ROLE`.
- Produces : `sample_program(program: dict[str, dict], illumination: float, step_min: int = 5) -> dict[str, list[list[float]]]`. Le programme doit être déjà validé. La clé est le rôle ; la valeur est `[[minute, valeur], ...]` de 0 à 1440 inclus. Pour `moon` : `enveloppe/100 × base`, où `base = min_level + (level − min_level) × illumination` si `follow_phase`, sinon `level`. Valeurs arrondies à 1 décimale. La minute 1440 vaut la minute 0.

- [ ] **Step 1 : tests**

```python
def test_sample_simple_and_moon():
    s = sample_program(default_programs("freshwater")["Normal"], illumination=0.5)
    assert list(s) == ["white", "red", "blue", "moon"]
    w = s["white"]
    assert len(w) == 289 and w[0] == [0, 0.0] and w[-1] == [1440, 0.0]
    assert w[180] == [900, 80.0]                          # 15:00
    assert w[126] == [630, 40.0]                          # 10:30, milieu de rampe
    assert s["moon"][276] == [1380, 1.5]                  # 23:00 : 3 % × 0,5
    assert s["moon"][180] == [900, 0.0]

def test_sample_moon_fixed_level():
    p = default_programs("freshwater")["Normal"]
    p["moon"] = {**p["moon"], "follow_phase": False}
    assert sample_program(p, illumination=0.0)["moon"][276] == [1380, 3.0]
```

- [ ] **Step 2 :** lancer `.venv/bin/pytest tests/test_samples.py -q`. Attendu : FAIL (ImportError).
- [ ] **Step 3 :** implémenter `sample_program` dans `program.py`.
- [ ] **Step 4 :** lancer `.venv/bin/pytest -q -p no:logging`. Attendu : tout PASS.
- [ ] **Step 5 :** `git add custom_components/aquarium_light/program.py tests/test_samples.py && git commit -m "Échantillonnage des courbes pour la carte"`

---

### Task 2: Commandes websocket (`websocket.py`)

**Files:** Create `custom_components/aquarium_light/websocket.py`. Modify `__init__.py` (dans `async_setup`, appeler `async_register_websocket(hass)`). Test `tests/test_websocket.py`.

**Interfaces:**
- Consumes : `sample_program` (tâche 1), `validate_programs`, `ProfileError`, `AquariumCoordinator` (attributs `programs`, `active_program`, `lamps`, `auto_enabled`, `maintenance_active`, `maintenance_until`, `moon_phase`, `moon_illumination`, `data.phase`), `CONF_PROGRAMS`.
- Produces : `async_register_websocket(hass: HomeAssistant) -> None`, avec 4 commandes :
  - `{"type": "aquarium_light/list"}` → `{"aquariums": [{"entry_id", "title"}]}` (entrées chargées seulement).
  - `{"type": "aquarium_light/get", "entry_id"}` → `{"entry_id", "title", "programs", "active_program", "roles_in_use": [rôles uniques des canaux, dans l'ordre], "phase", "moon": {"phase", "illumination": %, 0 décimale}, "maintenance": {"active", "until": ISO | None}, "auto_enabled", "now_minute": int (minute locale), "samples": sample_program(programme actif)}`.
  - `{"type": "aquarium_light/preview", "entry_id", "program": {rôle: courbe}}` → `{"samples"}`. Le programme est validé par `validate_programs({"_": program})["_"]`. Une `ProfileError` donne `connection.send_error(msg_id, err.code, err.detail)`.
  - `{"type": "aquarium_light/save", "entry_id", "name", "program"}` → `{"ok": True}`. Elle valide l'ensemble des programmes avec `name` remplacé, puis appelle `hass.config_entries.async_update_entry(entry, options={**options, "programs": validated})`, ce qui déclenche le rechargement. Erreurs : `unknown_program` (nom absent), les codes de `ProfileError`.
  - Une entrée absente, d'un autre domaine ou non chargée renvoie l'erreur `not_loaded` pour `get`, `preview` et `save`.
- Les commandes sont `@websocket_api.async_response`. Pas d'exigence d'admin pour `list` et `get`. `preview` et `save` exigent `@websocket_api.require_admin`, car elles modifient ou simulent la configuration.

- [ ] **Step 1 : tests** (`hass_ws_client`, `setup_aquarium` de `tests/common.py`)

```python
async def test_list_and_get(hass, freezer, hass_ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "aquarium_light/list"})
    r = await ws.receive_json()
    assert r["success"] and r["result"] == {"aquariums": [{"entry_id": entry.entry_id, "title": "Bac salon"}]}
    await ws.send_json({"id": 2, "type": "aquarium_light/get", "entry_id": entry.entry_id})
    r = (await ws.receive_json())["result"]
    assert r["active_program"] == "Normal" and r["roles_in_use"] == ["white"] and r["now_minute"] == 900
    assert r["phase"] == "day" and r["maintenance"] == {"active": False, "until": None}
    assert r["samples"]["white"][180] == [900, 80.0] and set(r["programs"]) == {"Normal", "Anti-algues"}

async def test_get_unknown_entry(hass, freezer, hass_ws_client):
    await setup_aquarium(hass, freezer)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "aquarium_light/get", "entry_id": "nope"})
    r = await ws.receive_json()
    assert not r["success"] and r["error"]["code"] == "not_loaded"

async def test_preview_valid_and_invalid(hass, freezer, hass_ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    ws = await hass_ws_client(hass)
    prog = {"white": {"mode": "simple", "sunrise": "09:00", "sunset": "21:00", "ramp_min": 60, "peak": 50}}
    await ws.send_json({"id": 1, "type": "aquarium_light/preview", "entry_id": entry.entry_id, "program": prog})
    r = await ws.receive_json()
    assert r["result"]["samples"]["white"][180] == [900, 50.0]
    assert entry.options["programs"]["Normal"]["white"]["peak"] == 80          # rien n'est sauvegardé
    bad = {"white": {**prog["white"], "sunset": "09:00"}}
    await ws.send_json({"id": 2, "type": "aquarium_light/preview", "entry_id": entry.entry_id, "program": bad})
    r = await ws.receive_json()
    assert not r["success"] and r["error"]["code"] == "invalid_ramp"

async def test_save_reloads_and_drives_lamp(hass, freezer, hass_ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    ws = await hass_ws_client(hass)
    prog = {**entry.options["programs"]["Normal"],
            "white": {"mode": "simple", "sunrise": "09:00", "sunset": "21:00", "ramp_min": 60, "peak": 50}}
    await ws.send_json({"id": 1, "type": "aquarium_light/save", "entry_id": entry.entry_id, "name": "Normal", "program": prog})
    assert (await ws.receive_json())["result"] == {"ok": True}
    await hass.async_block_till_done()
    assert entry.options["programs"]["Normal"]["white"]["peak"] == 50.0 and on[-1].data["brightness"] == 128

async def test_save_unknown_program(hass, freezer, hass_ws_client):
    ...  # name "Supprimé" → error code "unknown_program", options inchangées
```

- [ ] **Step 2 :** lancer `.venv/bin/pytest tests/test_websocket.py -q -p no:logging`. Attendu : FAIL (commande inconnue).
- [ ] **Step 3 :** implémenter `websocket.py` et l'appel dans `async_setup`.
- [ ] **Step 4 :** lancer `.venv/bin/pytest -q -p no:logging`. Attendu : tout PASS.
- [ ] **Step 5 :** `git add -A custom_components tests && git commit -m "Commandes websocket pour la carte : list, get, preview, save"`

---

### Task 3: Livraison de la carte (`frontend_setup.py`, manifest)

**Files:** Create `custom_components/aquarium_light/frontend_setup.py` et un fichier provisoire `frontend/aquarium-light-card.js` (contenu : un commentaire, remplacé en tâche 5). Modify `__init__.py`, `manifest.json`. Test `tests/test_frontend_setup.py`.

**Interfaces:**
- Produces :
  - `FRONTEND_URL = "/aquarium_light/frontend"` ;
  - `CARD_URL = f"{FRONTEND_URL}/aquarium-light-card.js?v={VERSION}"`, avec `VERSION = "2.1.0"` (lu depuis `entity.VERSION`, à mettre à jour à 2.1.0) ;
  - `async_register_frontend(hass) -> bool`. Elle renvoie False sans rien faire si `hass.http is None` ou si `"frontend" not in hass.config.components`. Sinon elle appelle `await hass.http.async_register_static_paths([StaticPathConfig(FRONTEND_URL, <dossier frontend>, cache_headers=False)])`, puis `frontend.add_extra_js_url(hass, CARD_URL)` (import paresseux de `homeassistant.components.frontend`). Une seule fois par démarrage, grâce à un drapeau dans `hass.data[DOMAIN]`.
- `async_setup` l'appelle. Comme `frontend` peut se charger après l'intégration, si `"frontend"` n'est pas encore chargé, l'appel est refait une fois sur l'événement `EVENT_HOMEASSISTANT_STARTED`.

- [ ] **Step 1 : tests**

```python
async def test_frontend_not_loaded_is_noop(hass):
    assert await async_register_frontend(hass) is False

async def test_frontend_registers_static_and_module(hass):
    hass.config.components.add("frontend")
    hass.http = MagicMock(async_register_static_paths=AsyncMock())
    with patch("homeassistant.components.frontend.add_extra_js_url") as add:
        assert await async_register_frontend(hass) is True
        assert await async_register_frontend(hass) is False          # une seule fois
    (cfg,), = hass.http.async_register_static_paths.call_args.args
    assert cfg.url_path == "/aquarium_light/frontend" and cfg.path.endswith("aquarium_light/frontend")
    add.assert_called_once_with(hass, "/aquarium_light/frontend/aquarium-light-card.js?v=2.1.0")
```

- [ ] **Step 2 :** lancer `.venv/bin/pytest tests/test_frontend_setup.py -q -p no:logging`. Attendu : FAIL (ImportError).
- [ ] **Step 3 :** implémenter, et mettre à jour `manifest.json` (`version` 2.1.0, `after_dependencies`) et `entity.VERSION`.
- [ ] **Step 4 :** lancer `.venv/bin/pytest -q -p no:logging`. Attendu : tout PASS.
- [ ] **Step 5 :** `git add -A custom_components tests && git commit -m "La carte est servie et enregistrée par l'intégration"`

---

### Task 4: Logique pure de la carte (`card-logic.js`)

**Files:** Create `custom_components/aquarium_light/frontend/card-logic.js`. Test `tests/js/card-logic.test.mjs`.

**Interfaces (exports ES) :**
- `parseHM(text: string) -> number` (minutes, `"10:30"` → 630) et `formatHM(minute) -> string` (modulo 1440, deux chiffres).
- `snapMinute(m) -> number` (multiple de 5, borné entre 0 et 1440) et `snapValue(v) -> number` (entier, borné entre 0 et 100).
- `toX(minute, width) / toMinute(x, width)` et `toY(value, height, pad) / toValue(y, height, pad)`. Repère : y = pad pour 100 %, y = height − pad pour 0 %. `toMinute` et `toValue` **n'arrondissent pas**.
- `handlesFor(curve) -> Array<{id, minute, value, axis: "x" | "y" | "xy"}>` (§7) :
  - simple : `sunrise` (x, value 0), `rampUp` (xy, minute = sunrise + ramp, value = peak), `rampDown` (xy, minute = sunset − ramp, value = peak), `sunset` (x, value 0), et si sieste : `siestaStart` (x, value = peak), `siestaEnd` (x, value = peak), `siestaLevel` (y, minute = milieu, value = level) ;
  - points : `p:<HH:MM>` (xy) pour chaque point ;
  - night : `level` (y, minute 0, value = level).
  Les minutes sont dans [0, 1440) ; pour un coucher après minuit, `sunset` vaut sa minute réelle (par exemple 60).
- `applyDrag(curve, handleId, minute, value) -> curve`. Elle renvoie un **nouvel** objet, arrondit (`snapMinute`, `snapValue`) et ne modifie que les champs de la poignée :
  - `sunrise` → `sunrise` ;
  - `sunset` → `sunset` ;
  - `rampUp` → `ramp_min = minute − sunrise` (au moins 5) et `peak` (au moins 1) ;
  - `rampDown` → `ramp_min = sunset − minute` (au moins 5) et `peak` ;
  - `siestaStart` / `siestaEnd` → heure de la sieste ;
  - `siestaLevel` → `level` borné entre 0 et `peak − 1` ;
  - `p:HH:MM` → déplace le point. Si la nouvelle heure est déjà prise par un autre point, l'heure ne change pas et seule la valeur change ;
  - `level` (night) → `level`, avec `min_level` ramené à `level` s'il le dépasse.
  La validité complète (ordre lever/coucher…) n'est **pas** vérifiée ici : c'est `preview` qui le fait.
- `addPoint(curve, minute, value) -> curve` (points seulement ; ne fait rien si l'heure existe déjà) et `removePoint(curve, "HH:MM") -> curve` (renvoie la même courbe s'il ne reste qu'un point).
- `ROLE_COLORS` (valeurs des Global Constraints) et `roleColor(role) -> string`.
- `ERRORS = {fr: {...}, en: {...}}` : un message court par code (`invalid_ramp`, `invalid_siesta`, `invalid_intensity`, `invalid_time`, `duplicate_time`, `empty_profile`, `no_main_curve`, `unknown_program`, `not_loaded`, `invalid_mode`, `invalid_structure`), et `errorText(code, lang) -> string` (repli en, puis le code brut).

- [ ] **Step 1 : tests** (`node:test`, `node:assert/strict`)

```js
const S = { mode: "simple", sunrise: "10:00", sunset: "20:00", ramp_min: 60, peak: 80, siesta: null };
test("handles simple", () => {
  assert.deepEqual(handlesFor(S).map(h => [h.id, h.minute, h.value, h.axis]), [
    ["sunrise", 600, 0, "x"], ["rampUp", 660, 80, "xy"], ["rampDown", 1140, 80, "xy"], ["sunset", 1200, 0, "x"]]);
});
test("drag rampUp changes ramp and peak, snapped", () => {
  assert.deepEqual(applyDrag(S, "rampUp", 693, 61.4), { ...S, ramp_min: 95, peak: 61 });
  assert.equal(S.ramp_min, 60);                                    // immuable
});
test("drag sunrise / sunset / rampDown", () => {
  assert.equal(applyDrag(S, "sunrise", 543, 0).sunrise, "09:05");
  assert.equal(applyDrag(S, "sunset", 1442, 0).sunset, "00:00");
  assert.equal(applyDrag(S, "rampDown", 1170, 90).ramp_min, 30);
});
test("drag clamps", () => {
  assert.equal(applyDrag(S, "rampUp", 590, 120).ramp_min, 5);
  assert.equal(applyDrag(S, "rampUp", 590, 120).peak, 100);
  const sz = { ...S, siesta: { start: "13:00", end: "15:00", level: 20 } };
  assert.equal(applyDrag(sz, "siestaLevel", 840, 95).siesta.level, 79);
});
test("points add, move, remove", () => {
  const P = { mode: "points", points: { "10:00": 0, "12:00": 50 }, interpolation: "linear" };
  assert.deepEqual(Object.keys(addPoint(P, 662, 30).points), ["10:00", "11:00", "12:00"]);
  assert.deepEqual(applyDrag(P, "p:12:00", 781, 40.6).points, { "10:00": 0, "13:00": 41 });
  assert.deepEqual(applyDrag(P, "p:12:00", 600, 40).points, { "10:00": 0, "12:00": 40 });  // heure déjà prise
});
test("remove last point refused", () => {
  const one = { mode: "points", points: { "10:00": 5 }, interpolation: "linear" };
  assert.equal(removePoint(one, "10:00"), one);
});
test("night level and coordinates", () => {
  const N = { mode: "night", level: 3, min_level: 2, follow_phase: true, ramp_min: 30 };
  assert.deepEqual(applyDrag(N, "level", 0, 1.2), { ...N, level: 1, min_level: 1 });
  assert.equal(toX(720, 1000), 500); assert.equal(toMinute(250, 1000), 360);
  assert.equal(toY(100, 300, 20), 20); assert.equal(toY(0, 300, 20), 280); assert.equal(toValue(150, 300, 20), 50);
  assert.equal(errorText("invalid_ramp", "fr").length > 0, true); assert.equal(errorText("zzz", "fr"), "zzz");
});
```

Note : pour le point déplacé à 13:00 (781 min → 780 après arrondi), les clés sont réordonnées par heure.

- [ ] **Step 2 :** lancer `node --test tests/js/`. Attendu : FAIL (module absent).
- [ ] **Step 3 :** implémenter `card-logic.js`.
- [ ] **Step 4 :** lancer `node --test tests/js/`. Attendu : PASS.
- [ ] **Step 5 :** `git add -A custom_components/aquarium_light/frontend tests/js && git commit -m "Logique pure de la carte : poignées, glissements, coordonnées"`

---

### Task 5: Web Component `aquarium-light-card`

**Files:** Modify (remplace le provisoire) `custom_components/aquarium_light/frontend/aquarium-light-card.js`. Test `tests/js/card-element.test.mjs`.

**Interfaces:**
- Consumes : tout `card-logic.js` (import relatif `./card-logic.js`), et les commandes websocket de la tâche 2 via `this._hass.callWS(...)`. Services : `hass.callService("aquarium_light", "set_program" | "start_maintenance" | "stop_maintenance", {aquarium: entry_id, ...})`.
- Produces :
  - `customElements.define("aquarium-light-card", AquariumLightCard)` et `customElements.define("aquarium-light-card-editor", AquariumLightCardEditor)` ;
  - `window.customCards.push({type: "aquarium-light-card", name: "Aquarium Light", description: "…", preview: false})` ;
  - méthodes de carte : `setConfig(config)` (accepte `{type, aquarium?}`), `set hass(hass)`, `getCardSize() → 6`, `static getConfigElement()`, `static getStubConfig() → {}`.
  - **État interne testable** : `this._state` (dernier `get`), `this._draft` (`{name, program}` ou `null`), `this._samples` (affichés), `this._selectedRole`, `this._error` (code ou `null`) ; méthode `async refresh()` (appelle `get` et ne remplace `this._samples` que si `this._draft === null`) ; méthode `async _preview()` (limitée à une demande par 150 ms ; met à jour `_samples` ou `_error`).

Comportement (§2, §6, §7) :
- **Premier `hass`** : `list` si aucun `aquarium` n'est configuré (on prend le premier), puis `refresh()` ; ensuite un `setInterval` de 60 s, arrêté dans `disconnectedCallback`.
- **Rendu** : shadow DOM, CSS avec les variables HA (`--card-background-color`, `--primary-text-color`, `--secondary-text-color`, `--divider-color`, `--primary-color`).
  - En-tête : titre ; `<select>` des programmes (au changement : `set_program`, puis `refresh`) ; phase traduite ; « 🌔 xx % » ; bouton Maintenance (bascule start/stop).
  - SVG : hauteur 220 px, largeur = largeur de la carte (ResizeObserver), `pad` 16 ; quadrillage toutes les 3 h avec libellés ; une polyline par rôle de `samples` (couleur `roleColor`, épaisseur 3 pour le rôle sélectionné, 1,5 sinon, pointillés si `_error`) ; le rôle `moon` est dessiné en zone remplie (opacité 0,25) ; une ligne verticale à `now_minute`.
  - Poignées du rôle sélectionné : cercle visible r = 7, cercle de prise transparent r = 14.
- **Légende** : une pastille par rôle du programme. Un clic la sélectionne. Rôles hors `roles_in_use` : estompés.
- **Édition** :
  - `pointerdown` sur une poignée : `setPointerCapture`. `pointermove` : `applyDrag`, puis `_draft` est mis à jour et `_preview()` appelé ; une infobulle affiche `HH:MM · xx %`. `pointerup` : fin.
  - Sur le SVG, `touch-action: none` seulement quand un rôle est sélectionné.
  - Courbe en points : un clic sur une zone vide appelle `addPoint` ; un double-clic, ou un appui de 500 ms sans mouvement, sur un point appelle `removePoint`.
  - Le programme édité est toujours le **programme actif** (celui du sélecteur).
- **Barre d'édition** (visible si `_draft`) : **Enregistrer** (désactivé si `_error`) appelle `save`, puis met `_draft` à null et lance `refresh` après 1 s (le temps du rechargement) ; **Annuler** met `_draft` et `_error` à null puis appelle `refresh` ; le message `errorText(_error, hass.language)` est affiché.
- **Éditeur** : un `<select>` des aquariums (via `list`) qui émet `config-changed` avec `{type, aquarium}`.
- Textes de l'interface : petit dictionnaire fr/en selon `hass.language` (libellés des phases, Enregistrer, Annuler, Maintenance, rôles).

- [ ] **Step 1 : test de fumée** (`tests/js/card-element.test.mjs`). Il simule `HTMLElement`, `customElements`, `window` et `ResizeObserver` avec des stubs minimaux définis dans le test, avant `await import(...)`. Pas de rendu DOM réel : on teste l'enregistrement et la logique d'état.

```js
test("registers card and editor", async () => {
  assert.ok(registry.has("aquarium-light-card") && registry.has("aquarium-light-card-editor"));
  assert.equal(globalThis.window.customCards[0].type, "aquarium-light-card");
});
test("refresh keeps draft", async () => {
  const card = new (registry.get("aquarium-light-card"))();
  card._render = () => {};                                   // pas de DOM dans node
  card.setConfig({ type: "custom:aquarium-light-card", aquarium: "E1" });
  card._hass = { language: "fr", callWS: async (m) => ({ samples: { white: [[0, 1]] }, programs: {}, active_program: "Normal",
                                                          roles_in_use: ["white"], now_minute: 0 }) };
  await card.refresh();
  assert.deepEqual(card._samples, { white: [[0, 1]] });
  card._draft = { name: "Normal", program: {} }; card._samples = { white: [[0, 9]] };
  await card.refresh();
  assert.deepEqual(card._samples, { white: [[0, 9]] });
});
test("setConfig rejects non-object", () => {
  const card = new (registry.get("aquarium-light-card"))();
  assert.throws(() => card.setConfig(null));
});
```

- [ ] **Step 2 :** lancer `node --test tests/js/`. Attendu : FAIL (le provisoire n'enregistre rien).
- [ ] **Step 3 :** implémenter le Web Component.
- [ ] **Step 4 :** lancer `node --test tests/js/` puis `.venv/bin/pytest -q -p no:logging`. Attendu : PASS.
- [ ] **Step 5 :** `git add -A custom_components/aquarium_light/frontend tests/js && git commit -m "Carte Lovelace : affichage des courbes et édition par glissement"`

---

### Task 6: Documentation et vérification finale

**Files:** Modify `README.md` : nouvelle section « Carte graphique » (ajout au tableau de bord : *Modifier le tableau de bord → Ajouter une carte → Aquarium Light*, configuration YAML `type: custom:aquarium-light-card` avec `aquarium` facultatif, gestes : glisser, appui sur une zone vide, appui long ou double-clic, Enregistrer/Annuler) et une ligne dans « Tests » pour `node --test tests/js/`.

- [ ] **Step 1 :** écrire la section README.
- [ ] **Step 2 :** lancer `.venv/bin/pytest -q -p no:logging` et `node --test tests/js/`. Attendu : tout PASS. Puis `node --check custom_components/aquarium_light/frontend/aquarium-light-card.js && node --check custom_components/aquarium_light/frontend/card-logic.js` : attendu, aucune sortie.
- [ ] **Step 3 :** `git add README.md && git commit -m "Documentation de la carte graphique"`
