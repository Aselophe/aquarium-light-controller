# Étape 1 (socle) du programmateur d'aquarium : plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Transformer l'intégration `aquarium_light` (une lampe, un canal, courbes 0-255) en programmateur multi-aquariums, multi-lampes et multicanal : courbes simple, avancée et nuit en %, lune suivant sa phase réelle, maintenance, préréglages eau douce / eau de mer, et migration de l'installation existante.

**Architecture:**
- Un aquarium correspond à une entrée de configuration. Chaque lampe est une sous-entrée de type `lamp` de cet aquarium.
- Tout le calcul est en Python pur, sans Home Assistant :
  - `curve.py` : courbes ;
  - `moon.py` : phase de la lune ;
  - `program.py` : programmes et préréglages ;
  - `engine.py` : lampes, canaux et commandes à envoyer.
- Un coordinateur par aquarium appelle `engine.py`, envoie les commandes aux lampes sans spam et conserve l'état dans un `Store`.
- Toute modification d'options ou de sous-entrée recharge l'entrée.

**Tech Stack:** Home Assistant custom integration (Python 3.13+), pytest + `pytest-homeassistant-custom-component` (installé : Home Assistant 2026.10.4), `freezer` (freezegun).

**Spec:** [docs/superpowers/specs/2026-12-22-programmateur-aquarium-design.md](../specs/2026-12-22-programmateur-aquarium-design.md). Lire le spec avant chaque tâche : les références « §n » renvoient à ses sections.

## Global Constraints

- Domaine `aquarium_light`. Aucune dépendance externe : `manifest.json` → `"requirements": []`.
- `curve.py`, `moon.py`, `program.py`, `engine.py`, `migration.py` n'importent **rien** de `homeassistant`.
- Intensités en % de 0 à 100 (flottants, arrondis à 1 décimale à la validation). Conversion en 0-255 seulement dans `engine.py` : `to_255(p) = floor(p * 255 / 100 + 0.5)`, borné entre 0 et 255.
- Formes de transition : `linear` ou `smooth`, avec `smooth(r) = 0.5 − 0.5·cos(π·r)`.
- Rôles prédéfinis, dans cet ordre : `white`, `blue`, `actinic`, `red`, `green`, `uv`, `moon`. Les rôles libres (texte non vide) sont acceptés.
- Lune : `SYNODIC_MONTH = 29.530588853` jours, nouvelle lune de référence `2000-01-06 18:14 UTC`, éclairement = `(1 − cos(2π·âge/SYNODIC_MONTH)) / 2`.
- Valeurs par défaut :
  - `update_interval` = 30 s (de 5 à 60) ;
  - maintenance : `level` = 100 %, `duration_min` = 60 (0 = pas de retour automatique) ;
  - `max_intensity` = 100 %.
- Une entité `light` appartient au plus à **une** lampe de **tout** le domaine.
- Toute chaîne visible par l'utilisateur est dans `strings.json`, `translations/en.json` et `translations/fr.json`. `strings.json` est identique à `en.json`.
- `ConfigFlow.VERSION = 2`. Le type de sous-entrée est `"lamp"`.
- Unique IDs conservés de la version 1 : `f"{entry_id}_active_profile"` (select programme) et `f"{entry_id}_auto_cycle"` (switch cycle).
- `hacs.json` → `"homeassistant": "2025.7.0"`. C'est le plancher sûr pour créer et reconfigurer des sous-entrées depuis l'interface.
- Commandes de test : `.venv/bin/pytest`. Lancer toute la suite à la fin de chaque tâche, pas seulement le nouveau test.

## Review Focus

1. **Lampe supprimée ou renommée dans Home Assistant** (`hass.states.get` renvoie `None`) : on l'ignore, on n'envoie rien, aucune exception, les autres lampes continuent. Test en tâche 6 : `test_missing_light_entity_is_skipped`.
2. **Programme supprimé ou renommé alors qu'une lampe ou l'aquarium l'utilise** : la lampe revient à « suivre l'aquarium », l'aquarium revient au premier programme. Pas de `KeyError`. Test en tâche 6 : `test_deleted_program_falls_back`.
3. **Jour de changement d'heure** (Europe/Paris, 2026-03-29, 02:00 → 03:00) : la courbe se calcule sur l'heure locale affichée, sans saut négatif ni exception. Test en tâche 6 : `test_dst_day`.
4. **Courbe dégénérée saisie par un débutant** (lever = coucher, pic à 0, rampe plus longue que la journée, sieste hors journée) : refusée dans le formulaire avec un message traduit, jamais enregistrée. Tests en tâche 1 (`test_validate_simple_rejects`) et en tâche 9 (`test_edit_curve_simple_errors`).
5. **Lampe indisponible au moment de la configuration** : impossible de connaître son mode couleur. Le formulaire répond `light_unavailable` au lieu de deviner. Test en tâche 8 : `test_lamp_unavailable_rejected`.

---

## File Structure

```
custom_components/aquarium_light/
  __init__.py        setup / unload / reload listener / async_migrate_entry / async_setup (services)
  const.py           constantes, rôles, défauts, clés d'options
  curve.py           [pur] validation + compilation + évaluation des courbes, fenêtre de nuit
  moon.py            [pur] âge, éclairement, nom de phase
  program.py         [pur] validation des programmes, rôle principal, compilation, préréglages
  engine.py          [pur] modèle lampe/canal, intensités, fusion, commandes, phase de l'aquarium
  migration.py       [pur] conversion v1 → v2
  coordinator.py     coordinateur par aquarium, stockage, maintenance, envoi anti-spam
  entity.py          bases AquariumEntity / LampEntity (appareils)
  select.py  switch.py  number.py  sensor.py
  lamp_flow.py       aides partagées pour les formulaires de lampe (détection de mode, slots, validation)
  config_flow.py     ConfigFlow v2, LampSubentryFlow, OptionsFlow
  services.py  services.yaml
  strings.json  translations/en.json  translations/fr.json  manifest.json
tests/
  common.py          aides de mise en place (lampes simulées, création d'aquarium)
  test_curve.py test_moon.py test_program.py test_engine.py test_migration.py
  test_config_flow.py test_options_flow.py test_coordinator.py test_entities.py test_services.py
```

`tests/test_integration.py` et `tests/curve_demo.py` sont supprimés à la tâche 6 : ils testent le comportement v1.

**Branche :** travailler sur `etape-1-socle`, créée à partir de `main`.

---

### Task 1: Moteur de courbes (`curve.py`)

**Files:**
- Modify (réécriture) : `custom_components/aquarium_light/curve.py`
- Test : `tests/test_curve.py`

**Interfaces:**
- Produces :
  - `class ProfileError(ValueError)` avec `.code: str` et `.detail: str` (conservée).
  - `parse_time(value: str) -> int` et `format_time(seconds: int) -> str` (conservées).
  - `SECONDS_PER_DAY = 86400`.
  - `@dataclass(frozen=True, slots=True) class CompiledCurve` :
    - `points: tuple[tuple[int, float], ...]` (secondes, %) ;
    - `shape: Literal["linear", "smooth"]` ;
    - `wrap: Literal["hold", "cyclic"]`.
  - `@dataclass(frozen=True, slots=True) class CurveValue` : `value: float`, `previous: tuple[int, float]`, `next: tuple[int, float]`.
  - `validate_curve(curve: Any, where: str) -> dict`.
  - `compile_curve(curve: dict) -> CompiledCurve` (modes `simple` et `points`).
  - `compile_night(curve: dict, window: tuple[int, int] | None) -> CompiledCurve`. L'enveloppe va de 0 à 100 ; le niveau réel est appliqué par `engine`.
  - `evaluate(curve: CompiledCurve, seconds: float) -> CurveValue`.
  - `night_window(curve: CompiledCurve) -> tuple[int, int] | None`.

Formats normalisés renvoyés par `validate_curve` (§8.3) :
- `{"mode": "simple", "sunrise": "HH:MM", "sunset": "HH:MM", "ramp_min": int, "peak": float, "siesta": None | {"start": "HH:MM", "end": "HH:MM", "level": float}}`
- `{"mode": "points", "points": {"HH:MM": float, ...}, "interpolation": "linear" | "smooth"}`. Points triés ; `interpolation` vaut `"linear"` par défaut.
- `{"mode": "night", "level": float, "min_level": float, "follow_phase": bool, "ramp_min": int}`. Défauts : `min_level` 0, `follow_phase` True, `ramp_min` 30.

Codes d'erreur : `invalid_structure`, `invalid_mode`, `invalid_time`, `invalid_intensity`, `duplicate_time`, `empty_profile`, `invalid_ramp`, `invalid_siesta`.

Règles de `simple` (toutes les durées s'entendent dans l'ordre de la journée, en traversant minuit si besoin) :
- `durée_jour = (sunset − sunrise) mod 86400 > 0` ;
- `1 ≤ ramp_min` et `2·ramp_min·60 ≤ durée_jour` ;
- `0 < peak ≤ 100` ;
- sieste : `sunrise + ramp ≤ start < end ≤ sunset − ramp` (en position dans la journée), `end − start ≥ ramp_min·60`, et `0 ≤ level < peak`.

- [ ] **Step 1 : écrire les tests qui échouent**

```python
def test_simple_shape():
    c = compile_curve(validate_curve({"mode": "simple", "sunrise": "10:00", "sunset": "20:00", "ramp_min": 60, "peak": 80}, "t"))
    assert c.shape == "smooth" and c.wrap == "cyclic"
    assert evaluate(c, 9.5 * 3600).value == 0
    assert evaluate(c, 10.5 * 3600).value == pytest.approx(40)        # milieu de rampe, courbe en S
    assert evaluate(c, 10.25 * 3600).value == pytest.approx(80 * (0.5 - 0.5 * math.cos(math.pi / 4)))
    assert evaluate(c, 15 * 3600).value == 80
    assert evaluate(c, 19.5 * 3600).value == pytest.approx(40)
    assert evaluate(c, 21 * 3600).value == 0

def test_simple_siesta():
    c = compile_curve(validate_curve({"mode": "simple", "sunrise": "11:00", "sunset": "17:00", "ramp_min": 60, "peak": 60,
                                      "siesta": {"start": "13:00", "end": "15:00", "level": 20}}, "t"))
    assert evaluate(c, 13 * 3600).value == 60
    assert evaluate(c, 13.25 * 3600).value == pytest.approx(40)       # transition de ramp/2 = 30 min
    assert evaluate(c, 14 * 3600).value == 20
    assert evaluate(c, 15 * 3600).value == 60

def test_simple_crosses_midnight():
    c = compile_curve(validate_curve({"mode": "simple", "sunrise": "14:00", "sunset": "01:00", "ramp_min": 60, "peak": 50}, "t"))
    assert evaluate(c, 0.25 * 3600).value > 0 and evaluate(c, 23 * 3600).value == 50 and evaluate(c, 2 * 3600).value == 0

def test_points_hold_and_smooth():
    raw = {"mode": "points", "points": {"22:00": 0, "15:00": 0.4, "17:00": 60}}
    v = validate_curve(raw, "t")
    assert list(v["points"]) == ["15:00", "17:00", "22:00"] and v["interpolation"] == "linear"
    c = compile_curve(v)
    assert c.wrap == "hold"
    assert evaluate(c, 16 * 3600).value == pytest.approx(30.2)
    assert evaluate(c, 23 * 3600).value == 0 and evaluate(c, 10 * 3600).value == 0   # dernier point maintenu
    s = compile_curve(validate_curve({**raw, "interpolation": "smooth"}, "t"))
    assert evaluate(s, 15.5 * 3600).value < evaluate(c, 15.5 * 3600).value

def test_night_window_and_night_curve():
    day = compile_curve(validate_curve({"mode": "simple", "sunrise": "10:00", "sunset": "20:00", "ramp_min": 60, "peak": 80}, "t"))
    assert night_window(day) == (20 * 3600, 10 * 3600)                # (début de nuit, fin de nuit)
    n = compile_night(validate_curve({"mode": "night", "level": 3}, "t"), night_window(day))
    assert evaluate(n, 23 * 3600).value == 100 and evaluate(n, 15 * 3600).value == 0
    assert evaluate(n, 20.25 * 3600).value == pytest.approx(50)       # rampe de 30 min
    assert evaluate(compile_night(validate_curve({"mode": "night", "level": 3}, "t"), None), 0).value == 0
    always = compile_curve(validate_curve({"mode": "points", "points": {"00:00": 100}}, "t"))
    assert night_window(always) is None

@pytest.mark.parametrize("curve,code", [
    ({"mode": "simple", "sunrise": "10:00", "sunset": "10:00", "ramp_min": 30, "peak": 80}, "invalid_ramp"),
    ({"mode": "simple", "sunrise": "10:00", "sunset": "11:00", "ramp_min": 31, "peak": 80}, "invalid_ramp"),
    ({"mode": "simple", "sunrise": "10:00", "sunset": "20:00", "ramp_min": 60, "peak": 0}, "invalid_intensity"),
    ({"mode": "simple", "sunrise": "10:00", "sunset": "20:00", "ramp_min": 60, "peak": 80,
      "siesta": {"start": "10:30", "end": "14:00", "level": 20}}, "invalid_siesta"),
    ({"mode": "simple", "sunrise": "10:00", "sunset": "20:00", "ramp_min": 60, "peak": 80,
      "siesta": {"start": "13:00", "end": "15:00", "level": 90}}, "invalid_siesta"),
    ({"mode": "points", "points": {"10:00": 101}}, "invalid_intensity"),
    ({"mode": "points", "points": {}}, "empty_profile"),
    ({"mode": "points", "points": {"10:00": 1, "10:00:30": 2}}, "duplicate_time"),
    ({"mode": "laser"}, "invalid_mode"),
    ([1, 2], "invalid_structure"),
])
def test_validate_simple_rejects(curve, code):
    with pytest.raises(ProfileError) as err:
        validate_curve(curve, "t")
    assert err.value.code == code
```

Note : le cas `sunrise == sunset` donne `durée_jour = 0`, donc le code d'erreur est `invalid_ramp`.

- [ ] **Step 2 : vérifier l'échec**
Lancer `.venv/bin/pytest tests/test_curve.py -v`. Attendu : FAIL (ImportError sur `compile_curve`).

- [ ] **Step 3 : implémenter dans `curve.py`**
  - `simple` se compile en points cyclic + smooth, dans l'ordre de la journée à partir de `sunrise` :
    - `sunrise→0`, `sunrise+ramp→peak` ;
    - avec sieste : `start→peak`, `start+ramp/2→level`, `end−ramp/2→level`, `end→peak` ;
    - `sunset−ramp→peak`, `sunset→0`.
    Les secondes sont stockées modulo 86400 et la liste est triée.
  - `evaluate` :
    - en mode `hold`, même logique que l'ancien `compute` : la valeur du dernier point est maintenue entre le dernier et le premier point ;
    - en mode `cyclic`, on interpole aussi entre le dernier point et le premier (portée `(first − last) mod 86400`).
    Le ratio passe par `smooth()` si `shape == "smooth"`.
  - `night_window` : échantillonne `evaluate` à chaque minute (1 440 valeurs) et prend la plus longue suite **cyclique** de minutes à `value == 0`. Elle renvoie `(début, fin)` en secondes, c'est-à-dire la première et la dernière minute à 0 de cette suite (pour 10:00-20:00 : `(20:00, 10:00)`). Elle renvoie `None` s'il n'y a aucune minute à 0, ou si les 1 440 minutes sont à 0.
  - `compile_night` : avec `window = (début, fin)`, `longueur = (fin − début) mod 86400` et `r = min(ramp_min·60, longueur / 2)`, les points sont `début→0`, `début+r→100`, `fin−r→100`, `fin→0`, en cyclic + smooth. Avec `window = None`, un seul point `(0, 0.0)` en hold.

- [ ] **Step 4 : vérifier que les tests passent**
Lancer `.venv/bin/pytest tests/test_curve.py -v`. Attendu : PASS.

- [ ] **Step 5 : commit**
`git add custom_components/aquarium_light/curve.py tests/test_curve.py && git commit -m "Moteur de courbes en % : simple, points, nuit"`

L'ancien `tests/test_integration.py` cassera à partir d'ici. C'est prévu, et il est supprimé à la tâche 6. Jusque-là, lancer la suite avec `--ignore=tests/test_integration.py`.

---

### Task 2: Phase de la lune (`moon.py`)

**Files:** Create `custom_components/aquarium_light/moon.py`, Test `tests/test_moon.py`

**Interfaces:**
- Produces :
  - `SYNODIC_MONTH: float` et `REFERENCE_NEW_MOON: datetime` (UTC) ;
  - `moon_age(when: datetime) -> float` (jours, dans `[0, SYNODIC_MONTH)`) ;
  - `illumination(when: datetime) -> float` (de 0 à 1) ;
  - `phase_key(when: datetime) -> str`, parmi `new_moon`, `waxing_crescent`, `first_quarter`, `waxing_gibbous`, `full_moon`, `waning_gibbous`, `last_quarter`, `waning_crescent`. Indice : `int(age / SYNODIC_MONTH * 8 + 0.5) % 8`.

`when` doit être conscient du fuseau horaire. Une date naïve lève `ValueError`.

- [ ] **Step 1 : tests**

```python
UTC = timezone.utc
def test_known_full_moon():
    d = datetime(2024, 1, 25, 17, 54, tzinfo=UTC)
    assert illumination(d) > 0.99 and phase_key(d) == "full_moon"
def test_known_new_moon():
    d = datetime(2025, 1, 29, 12, 36, tzinfo=UTC)
    assert illumination(d) < 0.01 and phase_key(d) == "new_moon"
def test_quarter_and_naive():
    d = REFERENCE_NEW_MOON + timedelta(days=SYNODIC_MONTH / 4)
    assert illumination(d) == pytest.approx(0.5) and phase_key(d) == "first_quarter"
    with pytest.raises(ValueError):
        illumination(datetime(2024, 1, 1))
```

- [ ] **Step 2 :** lancer `.venv/bin/pytest tests/test_moon.py -v`. Attendu : FAIL (module absent).
- [ ] **Step 3 :** implémenter `moon.py` selon les Interfaces.
- [ ] **Step 4 :** lancer `.venv/bin/pytest tests/test_moon.py -v`. Attendu : PASS.
- [ ] **Step 5 :** `git add custom_components/aquarium_light/moon.py tests/test_moon.py && git commit -m "Calcul de la phase de la lune"`

---

### Task 3: Programmes et préréglages (`program.py`, `const.py`)

**Files:** Create `custom_components/aquarium_light/program.py`, Modify `custom_components/aquarium_light/const.py`, Test `tests/test_program.py`

**Interfaces:**
- Consumes : `validate_curve`, `compile_curve`, `compile_night`, `night_window`, `CompiledCurve`, `ProfileError` (tâche 1).
- Produces :
  - `const.ROLES: tuple[str, ...]`, `const.MOON_ROLE = "moon"`, `const.WATER_TYPES = ("freshwater", "saltwater")` ;
  - clés d'options `const.CONF_PROGRAMS = "programs"`, `CONF_WATER_TYPE = "water_type"`, `CONF_MAINTENANCE_LEVEL = "maintenance_level"`, `CONF_MAINTENANCE_DURATION = "maintenance_duration"`, `CONF_UPDATE_INTERVAL = "update_interval"` ;
  - `const.DEFAULT_OPTIONS_BASE = {maintenance_level: 100, maintenance_duration: 60, update_interval: 30}` ;
  - `validate_programs(data: Any) -> dict[str, dict[str, dict]]` ;
  - `main_role(program: dict[str, dict]) -> str | None` ;
  - `compile_program(program: dict[str, dict]) -> dict[str, CompiledCurve]` ;
  - `default_programs(water_type: str) -> dict[str, dict[str, dict]]`.

Règles :
- `validate_programs` :
  - un dict non vide (sinon `no_profile`) ;
  - noms de programmes : texte non vide après `strip`, sans doublon après `strip` (sinon `invalid_name`) ;
  - pour chaque programme, un dict non vide `rôle → courbe` (sinon `empty_profile`) ;
  - les rôles sont du texte non vide ;
  - chaque courbe passe par `validate_curve(curve, f"{nom} / {rôle}")` ;
  - un programme dont toutes les courbes sont en mode `night` lève `no_main_curve`.
- `main_role` renvoie `"white"` s'il est présent et pas en mode night, sinon le premier rôle non night dans l'ordre d'insertion.
- `compile_program` compile les rôles non night avec `compile_curve`, et les rôles night avec `compile_night(c, night_window(compiled[main_role]))`.
- `default_programs` reprend exactement les valeurs du §13 :
  - **eau douce** :
    - « Normal » : `white` simple 10:00-20:00, ramp 60, pic 80 ; `red` idem, pic 40 ; `blue` idem, pic 20 ; `moon` night level 3, ramp 30.
    - « Anti-algues » : `white` simple 11:00-17:00, ramp 60, pic 60, sieste 13:00-15:00 à 20 ; `moon` night 3.
  - **eau de mer** :
    - « Récif » : `blue` et `actinic` simple 09:00-21:00, ramp 90, pic 90 ; `white` 11:00-19:00, ramp 90, pic 60 ; `uv` 11:00-19:00, ramp 60, pic 30 ; `moon` night 3.
    - « Acclimatation douce » : mêmes courbes, pics divisés par 2.
  - Un type d'eau inconnu lève `ValueError`.

- [ ] **Step 1 : tests**

```python
@pytest.mark.parametrize("wt", ["freshwater", "saltwater"])
def test_presets_are_valid(wt):
    progs = default_programs(wt)
    assert validate_programs(progs) == progs
    for p in progs.values():
        compile_program(p)                                   # ne lève pas
def test_preset_names():
    assert list(default_programs("freshwater")) == ["Normal", "Anti-algues"]
    assert list(default_programs("saltwater")) == ["Récif", "Acclimatation douce"]
def test_main_role():
    assert main_role(default_programs("saltwater")["Récif"]) == "white"
    assert main_role({"blue": {"mode": "points", "points": {"10:00": 5}}, "moon": {"mode": "night", "level": 3}}) == "blue"
def test_moon_follows_main_window():
    c = compile_program(default_programs("freshwater")["Normal"])
    assert evaluate(c["moon"], 23 * 3600).value == 100 and evaluate(c["moon"], 12 * 3600).value == 0
@pytest.mark.parametrize("data,code", [({}, "no_profile"), ({" ": {"white": {"mode": "points", "points": {"10:00": 1}}}}, "invalid_name"),
    ({"A": {}}, "empty_profile"), ({"A": {"moon": {"mode": "night", "level": 3}}}, "no_main_curve")])
def test_validate_programs_rejects(data, code):
    with pytest.raises(ProfileError) as err:
        validate_programs(data)
    assert err.value.code == code
```

- [ ] **Step 2 :** lancer `.venv/bin/pytest tests/test_program.py -v`. Attendu : FAIL.
- [ ] **Step 3 :** implémenter `program.py` et ajouter les constantes dans `const.py`. Laisser en place les anciennes constantes encore utilisées par le code v1 ; elles sont retirées à la tâche 6.
- [ ] **Step 4 :** lancer `.venv/bin/pytest tests/test_program.py tests/test_curve.py tests/test_moon.py -v`. Attendu : PASS.
- [ ] **Step 5 :** `git add -A custom_components/aquarium_light/program.py custom_components/aquarium_light/const.py tests/test_program.py && git commit -m "Programmes multi-rôles et préréglages eau douce / eau de mer"`

---

### Task 4: Moteur lampes et canaux (`engine.py`)

**Files:** Create `custom_components/aquarium_light/engine.py`, Test `tests/test_engine.py`

**Interfaces:**
- Consumes : `compile_program`, `evaluate`, `CompiledCurve`, `CurveValue`, `const.MOON_ROLE`.
- Produces :
  - `COMPONENTS: dict[str, tuple[str, ...]] = {"brightness": ("brightness",), "rgb": ("r","g","b"), "rgbw": ("r","g","b","w"), "rgbww": ("r","g","b","cw","ww")}`.
  - `@dataclass(frozen=True) Channel(entity_id: str, component: str, role: str, scale: float, offset_min: int)`.
  - `@dataclass(frozen=True) Lamp(lamp_id: str, name: str, modes: dict[str, str], channels: tuple[Channel, ...])`.
  - `lamp_from_subentry(subentry_id: str, title: str, data: Mapping) -> Lamp`. Format de `data` : `{"modes": {entity_id: mode}, "channels": [{"entity_id", "component", "role", "scale", "offset_min"}]}`. Ce format est stable et documenté dans le README.
  - `@dataclass(frozen=True) AquariumState(active_program: str, lamp_programs: Mapping[str, str | None], max_intensity: float, maintenance_level: float | None, illumination: float)`. `maintenance_level` vaut `None` hors maintenance.
  - `@dataclass(frozen=True) LightCommand(entity_id: str, service: Literal["turn_on","turn_off"], data: Mapping[str, Any])`.
  - `@dataclass(frozen=True) ChannelValue(lamp_id: str, index: int, channel: Channel, program: str, value: float, curve: CurveValue | None)`.
  - `@dataclass(frozen=True) EngineResult(channels: tuple[ChannelValue, ...], commands: dict[str, LightCommand], phase: str)`.
  - `class Engine` :
    - `__init__(self, programs: dict[str, dict[str, dict]])` compile tous les programmes une fois ;
    - `compute(self, lamps: Sequence[Lamp], state: AquariumState, seconds: float, auto_enabled: bool) -> EngineResult`.
  - `build_command(entity_id: str, mode: str, values: Mapping[str, float]) -> LightCommand`.

Règles (§8.4, §8.5, §9, §11) :
- **Programme d'une lampe** : `state.lamp_programs.get(lamp_id)` s'il existe dans `programs`, sinon `state.active_program`. Si `active_program` n'existe pas non plus, on prend le premier programme.
- **Canal hors maintenance** :
  - si le rôle n'est pas dans le programme : `value = 0` et `curve = None` ;
  - sinon `cv = evaluate(curve, seconds − offset_min·60)`.
  - Pour un rôle non lune : `value = cv.value × scale/100 × max_intensity/100`.
  - Pour le rôle lune : `base = (min_level + (level − min_level) × illumination) if follow_phase else level`, puis `value = cv.value/100 × base × scale/100 × max_intensity/100`. Les valeurs `level`, `min_level` et `follow_phase` sont lues dans la courbe brute du programme.
  - Le résultat est borné entre 0 et 100.
- **En maintenance** (`maintenance_level` n'est pas `None`) : chaque canal non lune vaut `maintenance_level`, sans tenir compte de scale ni de max ; le canal lune vaut 0.
- **Fusion** : pour chaque `(entity_id, component)`, on prend le maximum des canaux qui visent cette cible.
- **`build_command`** :
  - mode `brightness` : `b = to_255(value)`. Si `b == 0`, `turn_off {entity_id}`, sinon `turn_on {entity_id, brightness: b}`.
  - modes couleur : `comps = [to_255(values.get(c, 0)) for c in COMPONENTS[mode]]` et `m = max(comps)`. Si `m == 0`, `turn_off`. Sinon `turn_on {entity_id, f"{mode}_color": tuple(floor(c*255/m + 0.5) for c in comps), brightness: m}`. La couleur est normalisée à 255 et l'intensité passe par `brightness`, car beaucoup d'intégrations (ESPHome, Hue…) normalisent la couleur et ignoreraient un RGB faible.
- **Phase** (pour le capteur §10) :
  - `"maintenance"` si maintenance ;
  - sinon `"off"` si `not auto_enabled` ;
  - sinon, sur le rôle principal du programme actif de l'aquarium, en mode `simple` :
    - `night` si la valeur est 0 ;
    - `sunrise` dans `[sunrise, sunrise+ramp)` ;
    - `siesta` dans `[start, end)` ;
    - `sunset` dans `[sunset−ramp, sunset)` ;
    - `day` dans les autres cas.
  - En mode `points` : `night` si la valeur est 0, sinon `sunrise` si le point suivant est plus haut que le précédent, `sunset` s'il est plus bas, `day` s'ils sont égaux.

- [ ] **Step 1 : tests** (programmes construits via `default_programs("freshwater")`, horloge `seconds` = 15 h sauf mention)

```python
W = Channel("light.a", "brightness", "white", 100, 0)
def lamp(*chs, modes=None, lid="L1"): return Lamp(lid, "Lampe", modes or {"light.a": "brightness"}, tuple(chs))
def st(**kw): return AquariumState(**({"active_program": "Normal", "lamp_programs": {}, "max_intensity": 100,
                                       "maintenance_level": None, "illumination": 1.0} | kw))
E = Engine(default_programs("freshwater"))

def test_single_channel_brightness():
    r = E.compute([lamp(W)], st(), 15 * 3600, True)
    assert r.commands["light.a"] == LightCommand("light.a", "turn_on", {"entity_id": "light.a", "brightness": 204})  # 80 %
    assert r.phase == "day"
def test_scale_max_offset():
    ch = Channel("light.a", "brightness", "white", 50, 30)
    r = E.compute([lamp(ch)], st(max_intensity=50), 10.5 * 3600, True)  # courbe vue à 10:00 → 0
    assert r.commands["light.a"].service == "turn_off"
    r = E.compute([lamp(ch)], st(max_intensity=50), 15 * 3600, True)
    assert r.channels[0].value == pytest.approx(20)                       # 80 × 0,5 × 0,5
def test_rgbw_normalised():
    chs = [Channel("light.c", "r", "red", 100, 0), Channel("light.c", "b", "blue", 100, 0), Channel("light.c", "w", "white", 100, 0)]
    r = E.compute([lamp(*chs, modes={"light.c": "rgbw"})], st(), 15 * 3600, True)
    # red 40 % → 102, blue 20 % → 51, white 80 % → 204 ; max = 204
    assert r.commands["light.c"].data == {"entity_id": "light.c", "rgbw_color": (128, 0, 64, 255), "brightness": 204}
def test_moon_phase_and_conflict_max():
    chs = [Channel("light.c", "b", "blue", 100, 0), Channel("light.c", "b", "moon", 100, 0)]
    night = E.compute([lamp(*chs, modes={"light.c": "rgb"})], st(illumination=0.5), 23 * 3600, True)
    assert night.channels[1].value == pytest.approx(1.5)                  # 3 % × 0,5
    assert night.commands["light.c"].data["brightness"] == 4              # to_255(1.5) = 4 (max bleu 0 / lune 1,5)
    new_moon = E.compute([lamp(*chs, modes={"light.c": "rgb"})], st(illumination=0.0), 23 * 3600, True)
    assert new_moon.commands["light.c"].service == "turn_off"
def test_maintenance():
    m = Channel("light.m", "brightness", "moon", 100, 0)
    r = E.compute([lamp(W, m, modes={"light.a": "brightness", "light.m": "brightness"})], st(maintenance_level=100, max_intensity=10), 23 * 3600, False)
    assert r.commands["light.a"].data["brightness"] == 255 and r.commands["light.m"].service == "turn_off"
    assert r.phase == "maintenance"
def test_lamp_program_override_and_fallback():
    r = E.compute([lamp(W)], st(lamp_programs={"L1": "Anti-algues"}), 14 * 3600, True)
    assert r.channels[0].program == "Anti-algues" and r.channels[0].value == pytest.approx(20)   # sieste
    r = E.compute([lamp(W)], st(lamp_programs={"L1": "Supprimé"}, active_program="Absent"), 15 * 3600, True)
    assert r.channels[0].program == "Normal"
def test_missing_role_is_zero_and_phases():
    uv = Channel("light.a", "brightness", "uv", 100, 0)
    assert E.compute([lamp(uv)], st(), 15 * 3600, True).commands["light.a"].service == "turn_off"
    assert E.compute([lamp(W)], st(), 10.5 * 3600, True).phase == "sunrise"
    assert E.compute([lamp(W)], st(), 23 * 3600, True).phase == "night"
    assert E.compute([lamp(W)], st(), 15 * 3600, False).phase == "off"
```

- [ ] **Step 2 :** lancer `.venv/bin/pytest tests/test_engine.py -v`. Attendu : FAIL.
- [ ] **Step 3 :** implémenter `engine.py` selon les Interfaces et les règles.
- [ ] **Step 4 :** lancer `.venv/bin/pytest tests/test_engine.py -v`. Attendu : PASS.
- [ ] **Step 5 :** `git add custom_components/aquarium_light/engine.py tests/test_engine.py && git commit -m "Moteur lampes/canaux : intensités, fusion, commandes"`

---

### Task 5: Conversion v1 → v2 (`migration.py`)

**Files:** Create `custom_components/aquarium_light/migration.py`, Test `tests/test_migration.py`

**Interfaces:**
- Consumes : `validate_programs` (tâche 3).
- Produces : `migrate_v1(data: Mapping, options: Mapping, light_name: str) -> tuple[dict, str, dict]`. La fonction renvoie `(options_v2, titre_lampe, données_lampe)`.

Règles (§14) :
- Profils v1 : `options["profiles"]`, ou à défaut les anciens profils par défaut (copiés en dur dans `migration.py` : `Normal`, `Entretien`, `Anti-algues` comme dans la v1).
- On retire le profil `"Entretien"`, sauf s'il est le seul.
- Chaque profil devient un programme `{"white": {"mode": "points", "points": {t: round(v*100/255, 1)}, "interpolation": "linear"}}`.
- Lampe : entité `options.get("light_entity", data["light_entity"])`, `modes = {entité: "brightness"}`, un canal `white` avec scale 100 et offset 0. Son titre est `light_name`.
- Options v2 : `{programs, water_type: "freshwater", **DEFAULT_OPTIONS_BASE}`. Le résultat passe par `validate_programs`.

- [ ] **Step 1 : tests**

```python
OLD = {"Normal": {"15:00": 1, "17:00": 153, "18:30": 190, "20:00": 153, "22:00": 0},
       "Entretien": {"00:00": 255, "23:59": 255}, "Anti-algues": {"16:00": 1, "17:30": 100, "19:30": 100, "21:00": 0}}
def old_exact(profile, s):                     # ancienne interpolation v1, recopiée ici comme référence
    pts = sorted((parse_time(t), v) for t, v in profile.items())
    if s < pts[0][0] or s >= pts[-1][0]: return pts[-1][1]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if a <= s < b: return va + (vb - va) * (s - a) / (b - a)

def test_migrate_values_match_v1():
    opts, title, lamp = migrate_v1({"light_entity": "light.aquarium_lampe"}, {"profiles": OLD}, "Lampe aquarium")
    assert list(opts["programs"]) == ["Normal", "Anti-algues"] and opts["water_type"] == "freshwater"
    assert lamp == {"modes": {"light.aquarium_lampe": "brightness"},
                    "channels": [{"entity_id": "light.aquarium_lampe", "component": "brightness", "role": "white", "scale": 100, "offset_min": 0}]}
    c = compile_program(opts["programs"]["Normal"])["white"]
    for minute in range(0, 1440, 7):
        assert evaluate(c, minute * 60).value == pytest.approx(old_exact(OLD["Normal"], minute * 60) / 2.55, abs=0.5)
def test_migrate_without_options_and_light_override():
    opts, _, lamp = migrate_v1({"light_entity": "light.a"}, {"light_entity": "light.b"}, "B")
    assert "Normal" in opts["programs"] and lamp["modes"] == {"light.b": "brightness"}
def test_only_entretien_is_kept():
    opts, _, _ = migrate_v1({"light_entity": "light.a"}, {"profiles": {"Entretien": {"00:00": 255}}}, "A")
    assert list(opts["programs"]) == ["Entretien"]
```

- [ ] **Step 2 :** lancer `.venv/bin/pytest tests/test_migration.py -v`. Attendu : FAIL.
- [ ] **Step 3 :** implémenter `migration.py`.
- [ ] **Step 4 :** lancer `.venv/bin/pytest tests/test_migration.py -v`. Attendu : PASS.
- [ ] **Step 5 :** `git add custom_components/aquarium_light/migration.py tests/test_migration.py && git commit -m "Conversion des profils v1 en programmes v2"`

---

### Task 6: Coordinateur, stockage, maintenance, installation (`coordinator.py`, `__init__.py`)

**Files:**
- Modify (réécriture) : `coordinator.py`, `__init__.py`, `const.py` (retirer les constantes v1 devenues inutiles)
- Create : `tests/common.py`, `tests/test_coordinator.py`
- Delete : `tests/test_integration.py`, `tests/curve_demo.py`
- Modify `config_flow.py` au minimum : `VERSION = 2` et une fonction de test qui crée l'entrée. Le vrai flow arrive à la tâche 8. Pour ne pas en dépendre ici, `tests/common.py` crée l'entrée directement avec `MockConfigEntry(domain=DOMAIN, version=2, title=..., options=..., subentries_data=[...])`.

**Interfaces:**
- Consumes : `Engine`, `EngineResult`, `AquariumState`, `lamp_from_subentry`, `LightCommand` (tâche 4), `illumination`, `phase_key` (tâche 2), `migrate_v1` (tâche 5).
- Produces (`AquariumCoordinator(DataUpdateCoordinator[EngineResult])`) :
  - attributs : `active_program: str`, `auto_enabled: bool`, `max_intensity: float`, `lamp_programs: dict[str, str | None]`, `maintenance_until: datetime | None`, `maintenance_active: bool`, `lamps: list[Lamp]`, `programs: dict`, `moon_phase: str`, `moon_illumination: float` ;
  - `async_load() -> None` ;
  - `async_set_program(name: str) -> None` (lève `ServiceValidationError` si le nom est inconnu) ;
  - `async_set_lamp_program(lamp_id: str, name: str | None) -> None` ;
  - `async_set_auto(enabled: bool) -> None` ;
  - `async_set_max_intensity(value: float) -> None` ;
  - `async_start_maintenance(duration_min: int | None = None, level: float | None = None) -> None` ;
  - `async_stop_maintenance() -> None` ;
  - `rename_program(old: str, new: str) -> None` (synchrone, appelée par le flow d'options avant le rechargement ; sauvegarde planifiée) ;
  - `async_shutdown()` annule le minuteur de maintenance.
- `__init__.py` :
  - `async_setup_entry` crée le coordinateur, `async_load`, premier rafraîchissement, `runtime_data`, plateformes, et un listener de mise à jour qui appelle `hass.config_entries.async_schedule_reload(entry.entry_id)`. Les sous-entrées déclenchent aussi les listeners (vérifié dans Home Assistant 2026.10).
  - `async_migrate_entry(hass, entry)` :
    - version 1 : `migrate_v1` (nom de lampe = `friendly_name` de l'entité, ou à défaut « Lampe »), `hass.config_entries.async_add_subentry(entry, ConfigSubentry(data=MappingProxyType(lamp), subentry_type="lamp", title=titre, unique_id=None))`, puis `async_update_entry(entry, data={}, options=opts, version=2, unique_id=None)`, et suppression dans le registre d'entités du capteur `f"{entry_id}_calculated_brightness"` ;
    - version > 2 : renvoie `False`.

Stockage `Store(hass, 1, f"aquarium_light.{entry_id}")` (même clé qu'en v1) :
- clés `active_program`, `auto_enabled`, `max_intensity`, `lamp_programs`, `maintenance_active`, `maintenance_until` (ISO ou `None`) ;
- lecture de secours de l'ancienne clé `active_profile` si `active_program` est absent.

Règles de rafraîchissement (`_async_update_data`) :
- **Heure** : `now = dt_util.now()`, `seconds = now.hour*3600 + now.minute*60 + now.second + now.microsecond/1e6`, en heure locale affichée. C'est le point 3 de la Review Focus.
- `illumination(dt_util.utcnow())`.
- Si la maintenance est active et que `maintenance_until` est dépassé : arrêter la maintenance (le minuteur le fait normalement ; ceci rattrape un redémarrage).
- `result = engine.compute(...)`. **On envoie** si `auto_enabled or maintenance_active`.
- **Anti-spam** :
  - `self._last_sent: dict[str, LightCommand]`. Pour chaque commande, on l'ignore si `self._force` est faux et que `_last_sent.get(entity) == commande`.
  - Si l'entité est absente ou `unavailable`, on retire `_last_sent[entity]` et on passe à la suivante : elle sera renvoyée à son retour.
  - En cas d'erreur `HomeAssistantError`, on journalise un warning et on ne met pas `_last_sent` à jour.
  - `_force` est mis à True par : le chargement, `set_program`, `set_lamp_program`, `set_auto(True)`, `set_max_intensity`, le début et la fin de la maintenance. Il repasse à False après un cycle d'envoi.
- **Transition** : si l'entité a `LightEntityFeature.TRANSITION` dans `supported_features`, qu'on n'est pas en maintenance et que la commande est `turn_on`, on ajoute `transition: update_interval` aux données envoyées. Cette clé n'est **pas** stockée dans `_last_sent`.
- **Maintenance** :
  - `start` : `level` par défaut = l'option `maintenance_level`, `duration` par défaut = l'option `maintenance_duration`. Avec une durée > 0, `maintenance_until = now + durée` et un minuteur `async_track_point_in_utc_time` appelle `async_stop_maintenance`.
  - `stop` : met `active` à False et `until` à None. Si le cycle est coupé, on ne renvoie rien : la lampe reste dans son état (§11).
  - Dans tous les cas : sauvegarde, puis `async_request_refresh` immédiat (`async_refresh`).
- Au chargement, une maintenance active dont `until` est dans le futur reprogramme son minuteur. Si `until` est dépassé, elle s'arrête.
- Au chargement, si `active_program` n'existe plus, on prend le premier programme. Les entrées de `lamp_programs` qui visent un programme ou une lampe disparus sont supprimées. Puis on sauvegarde.

`tests/common.py` fournit :
- `async def setup_aquarium(hass, freezer, *, when="2026-12-22 15:00:00", lights: dict[str, dict] = {"light.a": {"supported_color_modes": ["brightness"]}}, lamps: list[dict] | None = None, options: dict | None = None) -> tuple[MockConfigEntry, list, list]`. Elle fixe le fuseau Europe/Paris, place l'horloge sur `when` interprété en heure de Paris (`freezer.move_to(datetime.fromisoformat(when).replace(tzinfo=ZoneInfo("Europe/Paris")))`), crée les états des lampes, simule `light.turn_on` et `turn_off` (`async_mock_service`), ajoute l'entrée et attend. Par défaut, une lampe `single` sur `light.a` avec un canal `white`, et les options = préréglages eau douce + `DEFAULT_OPTIONS_BASE`.
- `def tick(hass, freezer, seconds)` : avance l'horloge et déclenche `async_fire_time_changed`.

- [ ] **Step 1 : tests** dans `tests/test_coordinator.py`

```python
async def test_sends_once_then_only_on_change(hass, freezer):
    entry, on, off = await setup_aquarium(hass, freezer, when="2026-12-22 10:30:00")
    assert on[-1].data == {"entity_id": "light.a", "brightness": 102}            # 40 % au milieu de la rampe
    n = len(on); await tick(hass, freezer, 0.5); assert len(on) == n              # pas de spam (refresh sans changement)
    await tick(hass, freezer, 60); assert len(on) == n + 1
async def test_transition_when_supported(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer, when="2026-12-22 10:30:00",
        lights={"light.a": {"supported_color_modes": ["brightness"], "supported_features": 32}})
    assert on[-1].data["transition"] == 30
async def test_missing_light_entity_is_skipped(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    hass.states.async_remove("light.a"); n = len(on)
    await tick(hass, freezer, 60); assert len(on) == n and entry.state.name == "LOADED"
    hass.states.async_set("light.a", "on", {"supported_color_modes": ["brightness"]})
    await tick(hass, freezer, 30); assert len(on) == n + 1                        # renvoyée à son retour
async def test_deleted_program_falls_back(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    c = entry.runtime_data
    await c.async_set_program("Anti-algues"); await c.async_set_lamp_program(c.lamps[0].lamp_id, "Anti-algues")
    hass.config_entries.async_update_entry(entry, options={**entry.options, "programs": {"Normal": entry.options["programs"]["Normal"]}})
    await hass.async_block_till_done()
    c = entry.runtime_data
    assert c.active_program == "Normal" and c.data.channels[0].program == "Normal"
async def test_dst_day(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer, when="2026-03-29 01:59:00")
    await tick(hass, freezer, 120)                                                # 01:59 → 03:01 locale
    assert entry.runtime_data.last_update_success
async def test_maintenance_timer_and_restart(hass, freezer):
    entry, on, off = await setup_aquarium(hass, freezer, when="2026-12-22 23:00:00")
    c = entry.runtime_data
    await c.async_start_maintenance(duration_min=60)
    assert on[-1].data["brightness"] == 255
    await hass.config_entries.async_reload(entry.entry_id); await hass.async_block_till_done()
    assert entry.runtime_data.maintenance_active
    await tick(hass, freezer, 3601)
    assert not entry.runtime_data.maintenance_active and off[-1].data == {"entity_id": "light.a"}
async def test_maintenance_with_auto_off_leaves_light(hass, freezer):
    entry, on, off = await setup_aquarium(hass, freezer, when="2026-12-22 23:00:00")
    c = entry.runtime_data; await c.async_set_auto(False); n_off = len(off)
    await c.async_start_maintenance(duration_min=0); assert on[-1].data["brightness"] == 255
    await c.async_stop_maintenance(); assert len(off) == n_off
async def test_migration_v1(hass, freezer):
    # entrée v1 telle que créée par l'ancienne version, état stocké avec "active_profile"
    ...  # MockConfigEntry(version=1, data={"light_entity": "light.a"}, options={"profiles": OLD})
         # hass_storage["aquarium_light.<id>"] = {"version": 1, "data": {"active_profile": "Anti-algues", "auto_enabled": True}}
         # entité de registre f"{id}_calculated_brightness" pré-créée
    # attendus : entry.version == 2, une sous-entrée "lamp", runtime_data.active_program == "Anti-algues",
    # unique_id du select == f"{id}_active_profile" conservé (tâche 7), capteur calculated_brightness absent du registre
```

`test_migration_v1` : écrire le corps complet à partir du commentaire. Ses assertions sur les entités sont activées à la tâche 7.

- [ ] **Step 2 :** lancer `.venv/bin/pytest tests/test_coordinator.py -v`. Attendu : FAIL.
- [ ] **Step 3 :** réécrire `coordinator.py` et `__init__.py`, supprimer les anciens tests, et réduire `select.py`, `sensor.py` et `switch.py` à des `async_setup_entry` qui n'ajoutent rien (ils sont réécrits à la tâche 7). `PLATFORMS` reste `[SELECT, SENSOR, SWITCH, NUMBER]` ; créer `number.py` vide de la même manière.
- [ ] **Step 4 :** lancer `.venv/bin/pytest -v`. Attendu : tout PASS.
- [ ] **Step 5 :** `git add -A && git commit -m "Coordinateur par aquarium : stockage, maintenance, envoi anti-spam, migration"`

---

### Task 7: Entités et appareils

**Files:** Modify `entity.py`, `select.py`, `switch.py`, `sensor.py`, `number.py`, `strings.json`, `translations/en.json`, `translations/fr.json`. Test `tests/test_entities.py`.

**Interfaces:**
- Consumes : `AquariumCoordinator` (tâche 6), `EngineResult.channels` et `.phase`.
- Produces :
  - `AquariumEntity(coordinator, key)` : `unique_id = f"{entry_id}_{key}"`, appareil `(DOMAIN, entry_id)`, nom = titre de l'entrée, modèle = `water_type` traduit (« Eau douce » / « Eau de mer »), `entry_type SERVICE` ;
  - `LampEntity(coordinator, lamp, key)` : `unique_id = f"{lamp.lamp_id}_{key}"`, appareil `(DOMAIN, lamp.lamp_id)` avec `via_device=(DOMAIN, entry_id)`, nom = titre de la sous-entrée. Ajoutées avec `async_add_entities([...], config_subentry_id=lamp.lamp_id)`.

| Entité | Clé (`translation_key`) | Comportement |
|---|---|---|
| select Programme | `active_profile` (clé v1 conservée) | options = noms des programmes, appelle `async_set_program` |
| switch Cycle automatique | `auto_cycle` (v1) | `async_set_auto` |
| switch Maintenance | `maintenance` | `async_start_maintenance()` / `async_stop_maintenance()` ; attribut `fin` = ISO ou `None` |
| number Intensité max | `max_intensity` | 0-100, pas 1, unité %, mode slider, `async_set_max_intensity` |
| sensor Phase | `phase` | `device_class ENUM`, options = `night, sunrise, day, siesta, sunset, maintenance, off`, états traduits |
| sensor Fin de maintenance | `maintenance_end` | `device_class TIMESTAMP`, `None` hors maintenance ou si la durée est illimitée |
| sensor Intensité (un par canal de lampe) | `channel_intensity`, unique_id `f"{lamp_id}_{index}_intensity"` | %, 1 décimale, `MEASUREMENT` ; nom traduit avec placeholder `{role}` (`translation_placeholders`) ; attributs `role`, `entity_id`, `composante`, `programme`, `valeur_courbe`, `point_precedent`, `point_suivant` (format `"HH:MM → x %"`) ; en plus pour `moon` : `phase_lune` (clé `phase_key`), `eclairement_lune` (%, 0 décimale) |
| select Programme de la lampe | `lamp_program` | options = `["follow", *programmes]`, état traduit pour `follow` (« Suivre l'aquarium » / « Follow aquarium ») ; `follow` → `async_set_lamp_program(id, None)` |

- [ ] **Step 1 : tests**

```python
async def test_aquarium_and_lamp_devices(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    dev = dr.async_get(hass); er_ = er.async_get(hass)
    aq = dev.async_get_device({(DOMAIN, entry.entry_id)}); lamp_id = next(iter(entry.subentries))
    lamp = dev.async_get_device({(DOMAIN, lamp_id)})
    assert lamp.via_device_id == aq.id
    sel = er_.async_get_entity_id("select", DOMAIN, f"{entry.entry_id}_active_profile")
    assert hass.states.get(sel).attributes["options"] == ["Normal", "Anti-algues"]
    sens = er_.async_get_entity_id("sensor", DOMAIN, f"{lamp_id}_0_intensity")
    assert hass.states.get(sens).state == "80.0" and hass.states.get(sens).attributes["role"] == "white"
    assert hass.states.get(er_.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_phase")).state == "day"
async def test_maintenance_switch_and_number(hass, freezer):
    ...  # switch maintenance on → on[-1] brightness 255, sensor maintenance_end == now+60 min ; off → retour à 204
         # number max_intensity = 50 → on[-1] brightness 102
async def test_lamp_program_select(hass, freezer):
    ...  # à 14:00, select lamp_program → "Anti-algues" → capteur canal "20.0" (palier de sieste)
         # → "follow" → retour à la valeur Normal
async def test_moon_sensor_attributes(hass, freezer):
    ...  # lampe avec un canal "moon" sur light.m, à 23:00 le 2026-12-22 :
         # attribut phase_lune == "full_moon" (âge ≈ 13,5 j, éclairement ≈ 97 %), eclairement_lune >= 95
```

Les tests en « ... » sont à écrire complètement à partir de leur commentaire, avec les valeurs indiquées.

Activer aussi les assertions d'entités de `test_migration_v1` (tâche 6).

- [ ] **Step 2 :** lancer `.venv/bin/pytest tests/test_entities.py -v`. Attendu : FAIL.
- [ ] **Step 3 :** implémenter les entités et leurs traductions (en et fr).
- [ ] **Step 4 :** lancer `.venv/bin/pytest -v`. Attendu : PASS.
- [ ] **Step 5 :** `git add -A && git commit -m "Entités aquarium et lampe, appareils liés"`

---

### Task 8: Création d'aquarium et formulaires de lampe (`config_flow.py`, `lamp_flow.py`)

**Files:** Create `lamp_flow.py`, Modify `config_flow.py` et les traductions. Test `tests/test_config_flow.py`.

**Interfaces:**
- Consumes : `default_programs`, `const.*`, format des données de lampe (tâche 4).
- Produces (`lamp_flow.py`) :
  - `detect_mode(state: State) -> str`, d'après `supported_color_modes` : contient `rgbww` → `"rgbww"`, sinon `rgbw` → `"rgbw"`, sinon un de `rgb`, `hs`, `xy` → `"rgb"`, sinon `"brightness"` ;
  - `channel_slots(modes: dict[str, str]) -> list[tuple[str, str]]` : `(entity_id, component)` dans l'ordre des entités choisies puis de `COMPONENTS[mode]` ;
  - `default_role(component: str) -> str` : brightness→white, r→red, g→green, b→blue, w/cw/ww→white ;
  - `validate_lamp_entities(hass, entity_ids: list[str], exclude_lamp_id: str | None) -> str | None`. Renvoie un code d'erreur : `no_light`, `light_unavailable` ou `light_in_use`. Elle parcourt toutes les sous-entrées `lamp` de toutes les entrées du domaine.
  - `class LampFlowMixin` : étapes `lamp` (nom, entités) et `channel` (répétée), et un résultat `self._lamp_title` / `self._lamp_data`, utilisés à la fois par `ConfigFlow` et `LampSubentryFlow`.

Écrans :
1. **ConfigFlow `user`** : `name` (texte, obligatoire) et `water_type` (select traduit `freshwater` / `saltwater`, défaut `freshwater`). Passe ensuite à l'étape `lamp`.
2. **`lamp`** : `lamp_name` (texte, défaut « Lampe ») et `lights` (EntitySelector domaine `light`, `multiple=True`). Erreurs de `validate_lamp_entities`.
3. **`channel`**, une fois par slot :
   - `description_placeholders` : `{"index": "2/4", "entity": nom, "component": composante traduite}` ;
   - champs : `role` (SelectSelector avec `ROLES` + `"none"`, `custom_value=True`, défaut `default_role`), `scale` (1-100, défaut 100), `offset_min` (-240 à 240, défaut 0) ;
   - les slots `none` sont ignorés ; si tous sont `none`, le dernier écran affiche l'erreur `no_channel` et on recommence au premier slot.
4. **Fin** :
   - ConfigFlow : `async_create_entry(title=name, data={}, options={programs: default_programs(wt), water_type: wt, **DEFAULT_OPTIONS_BASE}, subentries=[{"subentry_type": "lamp", "title": lamp_name, "data": lamp_data, "unique_id": None}])` ;
   - `LampSubentryFlow.async_step_user` : `async_create_entry(title, data)` ;
   - `async_step_reconfigure` : mêmes étapes pré-remplies avec la sous-entrée, puis `async_update_and_abort`.
- `ConfigFlow.async_get_supported_subentry_types` renvoie `{"lamp": LampSubentryFlow}`. Plusieurs aquariums peuvent porter le même nom : pas d'unique_id.
- Le choix du programme de la lampe n'est **pas** dans le formulaire : il se fait par le select de la lampe (tâche 7). C'est une adaptation du §12 étape 4, pour éviter deux sources de vérité.

- [ ] **Step 1 : tests**

```python
async def test_create_aquarium_with_rgbw_lamp(hass, freezer):
    hass.states.async_set("light.c", "on", {"supported_color_modes": ["rgbw"], "friendly_name": "Rampe"})
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"name": "Bac salon", "water_type": "freshwater"})
    assert r["step_id"] == "lamp"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"lamp_name": "Rampe", "lights": ["light.c"]})
    for role in ["red", "none", "blue", "white"]:                     # r, g, b, w
        assert r["step_id"] == "channel"
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"role": role, "scale": 100, "offset_min": 0})
    assert r["type"] is FlowResultType.CREATE_ENTRY and r["title"] == "Bac salon"
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    (sub,) = entry.subentries.values()
    assert sub.data["modes"] == {"light.c": "rgbw"} and [c["role"] for c in sub.data["channels"]] == ["red", "blue", "white"]
    assert list(entry.options["programs"]) == ["Normal", "Anti-algues"]
async def test_lamp_unavailable_rejected(hass, freezer):
    hass.states.async_set("light.x", "unavailable")
    ...  # étape lamp avec ["light.x"] → errors == {"base": "light_unavailable"} ; entité absente → idem
async def test_light_in_use_across_aquariums(hass, freezer):
    ...  # aquarium 1 avec light.a (setup_aquarium) ; 2e aquarium, étape lamp avec light.a → {"base": "light_in_use"}
async def test_add_and_reconfigure_lamp_subentry(hass, freezer):
    ...  # hass.config_entries.subentries.async_init((entry_id, "lamp"), context={"source": "user"}) avec light.b
         # → 2 sous-entrées, entités de la nouvelle lampe créées après rechargement
         # reconfigure de la 1re lampe : scale 50 → on[-1] brightness 102 à 15:00 ; garder light.a n'est pas « in use »
async def test_all_channels_none(hass, freezer):
    ...  # lampe brightness, rôle "none" → errors == {"base": "no_channel"}, retour à l'étape channel 1/1
```

- [ ] **Step 2 :** lancer `.venv/bin/pytest tests/test_config_flow.py -v`. Attendu : FAIL.
- [ ] **Step 3 :** implémenter `lamp_flow.py` et `config_flow.py`, avec les traductions : écrans `user`, `lamp`, `channel` ; `config_subentries.lamp` (`user`, `reconfigure`, `channel`) ; erreurs ; sélecteurs `water_type` et `role` (rôles traduits).
- [ ] **Step 4 :** lancer `.venv/bin/pytest -v`. Attendu : PASS.
- [ ] **Step 5 :** `git add -A && git commit -m "Création d'aquarium et ajout/reconfiguration de lampes"`

---

### Task 9: Options de l'aquarium (programmes, courbes, maintenance, réglages)

**Files:** Modify `config_flow.py` (classe `AquariumOptionsFlow`) et les traductions. Test `tests/test_options_flow.py`.

**Interfaces:**
- Consumes : `validate_curve`, `validate_programs`, `ProfileError`, `default_programs`, `coordinator.rename_program`.
- Produces : `AquariumOptionsFlow(OptionsFlow)` avec un menu `init` → `add_program`, `rename_program`, `delete_program`, `edit_curve`, `edit_json`, `maintenance`, `settings`.

Écrans :
- `add_program` : `name`, `copy_from` (select facultatif parmi les programmes). Sans copie, le programme est créé avec une courbe `white` simple 10:00-20:00, ramp 60, pic 80. Erreurs : `invalid_name` (vide ou existant).
- `rename_program` : `program`, `new_name`. Appelle `config_entry.runtime_data.rename_program(old, new)` avant d'enregistrer les options.
- `delete_program` : `program`. Erreur `last_program` s'il ne reste qu'un programme.
- `edit_curve` en trois écrans :
  1. `program`, `role` (select `ROLES`, `custom_value`), `mode` (`simple`, `points`, `night`, `delete`) ;
  2. selon le mode :
     - `curve_simple` : `sunrise`, `sunset` (TimeSelector), `ramp_min`, `peak`, `siesta` (booléen), `siesta_start`, `siesta_end`, `siesta_level` ;
     - `curve_points` : `points_json` (texte multiligne `{"HH:MM": %}`), `interpolation` ;
     - `curve_night` : `level`, `min_level`, `follow_phase`, `ramp_min` ;
     - `delete` retire le rôle.
     Les écrans sont pré-remplis avec la courbe existante si son mode est le même.
  3. Validation : `validate_curve` **puis** `validate_programs` sur l'ensemble modifié (ce qui attrape `no_main_curve`). Un `ProfileError` s'affiche dans `errors={"base": err.code}` et on reste sur l'écran.
- `edit_json` : tous les programmes en JSON (le format du §8.2, stable pour l'étape 3). Erreurs : `invalid_json` et les codes de `ProfileError`.
- `maintenance` : `maintenance_level` (1-100) et `maintenance_duration` (0-1440 min, 0 = illimité).
- `settings` : `water_type`, `update_interval` (5-60) et `reset_programs` (booléen, défaut False ; s'il est coché, `programs = default_programs(water_type)`).
- Chaque écran validé fait `async_create_entry(data={**options, ...})`. Le listener recharge l'entrée.

- [ ] **Step 1 : tests**

```python
async def test_edit_curve_simple(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "edit_curve"})
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"program": "Normal", "role": "white", "mode": "simple"})
    assert r["step_id"] == "curve_simple"
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"sunrise": "09:00:00", "sunset": "21:00:00", "ramp_min": 60,
        "peak": 50, "siesta": False})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["programs"]["Normal"]["white"]["peak"] == 50 and on[-1].data["brightness"] == 128
@pytest.mark.parametrize("form,code", [
    ({"sunrise": "10:00:00", "sunset": "10:00:00", "ramp_min": 60, "peak": 50, "siesta": False}, "invalid_ramp"),
    ({"sunrise": "10:00:00", "sunset": "20:00:00", "ramp_min": 60, "peak": 50, "siesta": True,
      "siesta_start": "10:10:00", "siesta_end": "12:00:00", "siesta_level": 10}, "invalid_siesta")])
async def test_edit_curve_simple_errors(hass, freezer, form, code):
    ...  # même parcours ; errors == {"base": code}, options inchangées
async def test_programs_add_rename_delete(hass, freezer):
    ...  # add "Vacances" copié de Normal ; select actif = "Vacances" ; rename → "Congés" : select actif == "Congés"
         # delete jusqu'au dernier → errors {"base": "last_program"}
async def test_night_only_program_rejected(hass, freezer):
    ...  # edit_curve Normal/white mode delete puis red, blue delete … jusqu'à ne laisser que moon → {"base": "no_main_curve"}
async def test_settings_and_maintenance(hass, freezer):
    ...  # settings water_type saltwater + reset_programs → programmes == ["Récif", "Acclimatation douce"]
         # maintenance level 70, durée 0 → switch maintenance on → brightness 179, sensor maintenance_end "unknown"
async def test_edit_json(hass, freezer):
    ...  # "{pas du json" → invalid_json ; points à 101 → invalid_intensity ; JSON valide → options remplacées
```

- [ ] **Step 2 :** lancer `.venv/bin/pytest tests/test_options_flow.py -v`. Attendu : FAIL.
- [ ] **Step 3 :** implémenter `AquariumOptionsFlow` et les traductions (en et fr) : menu, écrans, champs, erreurs.
- [ ] **Step 4 :** lancer `.venv/bin/pytest -v`. Attendu : PASS.
- [ ] **Step 5 :** `git add -A && git commit -m "Options : programmes, courbes simple/points/nuit, maintenance, réglages"`

---

### Task 10: Services

**Files:** Create `services.py`, `services.yaml`. Modify `__init__.py` (`async_setup` qui enregistre les services une seule fois) et les traductions (section `services`). Test `tests/test_services.py`.

**Interfaces:**
- Consumes : méthodes du coordinateur (tâche 6).
- Produces : services `aquarium_light.start_maintenance {aquarium, duration_min?, level?}`, `aquarium_light.stop_maintenance {aquarium}`, `aquarium_light.set_program {aquarium, program}`.
  - `aquarium` est un `config_entry_id`, avec un sélecteur `config_entry: {integration: aquarium_light}` dans `services.yaml`.
  - Une entrée inconnue ou non chargée lève `ServiceValidationError` (clé de traduction `aquarium_not_loaded`). Un programme inconnu lève `ServiceValidationError` (`unknown_program`).
- La commande websocket et `save_program` du §10 sont **reportées à l'étape 3** (le spec dit « seulement si c'est simple » ; YAGNI).

- [ ] **Step 1 : tests**

```python
async def test_services(hass, freezer):
    entry, on, off = await setup_aquarium(hass, freezer, when="2026-12-22 23:00:00")
    await hass.services.async_call(DOMAIN, "start_maintenance", {"aquarium": entry.entry_id, "duration_min": 5, "level": 50}, blocking=True)
    assert on[-1].data["brightness"] == 128
    await hass.services.async_call(DOMAIN, "stop_maintenance", {"aquarium": entry.entry_id}, blocking=True)
    assert off[-1].data == {"entity_id": "light.a"}
    await hass.services.async_call(DOMAIN, "set_program", {"aquarium": entry.entry_id, "program": "Anti-algues"}, blocking=True)
    assert entry.runtime_data.active_program == "Anti-algues"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "set_program", {"aquarium": entry.entry_id, "program": "Inconnu"}, blocking=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "stop_maintenance", {"aquarium": "nope"}, blocking=True)
```

- [ ] **Step 2 :** lancer `.venv/bin/pytest tests/test_services.py -v`. Attendu : FAIL.
- [ ] **Step 3 :** implémenter les services, `services.yaml` et leurs traductions.
- [ ] **Step 4 :** lancer `.venv/bin/pytest -v`. Attendu : PASS.
- [ ] **Step 5 :** `git add -A && git commit -m "Services maintenance et programme"`

---

### Task 11: Publication (manifest, HACS, README)

**Files:** Modify `manifest.json`, `hacs.json`, `README.md`.

- [ ] **Step 1 : `manifest.json`**
  - `"documentation": "https://github.com/Aselophe/aquarium-light-controller"` ;
  - `"issue_tracker": "https://github.com/Aselophe/aquarium-light-controller/issues"` ;
  - `"codeowners": ["@Aselophe"]` ;
  - `"version": "2.0.0"` ;
  - `"integration_type": "hub"` : un aquarium regroupe des appareils lampes, c'est un hub.

  `hacs.json` → `"homeassistant": "2025.7.0"`.
- [ ] **Step 2 : `README.md` réécrit en français** :
  - installation (HACS, dépôt personnalisé, ou copie manuelle) ;
  - création d'un aquarium et ajout de lampes ;
  - rôles et canaux (exemples : lampe simple, RGBW, une entité par canal) ;
  - les trois modes de courbe avec un exemple JSON chacun ;
  - lumière de nuit et phase de la lune ;
  - maintenance (switch et services) ;
  - entités ;
  - format JSON des programmes et des lampes ;
  - migration depuis la version 1 ;
  - tests.
- [ ] **Step 3 : vérification**
  - `.venv/bin/pytest -v` : attendu, tout PASS ;
  - `.venv/bin/python -c "import json;[json.load(open(f)) for f in ['custom_components/aquarium_light/manifest.json','hacs.json','custom_components/aquarium_light/strings.json','custom_components/aquarium_light/translations/fr.json','custom_components/aquarium_light/translations/en.json']]"` : attendu, aucune sortie ;
  - `diff <(python3 -m json.tool custom_components/aquarium_light/strings.json) <(python3 -m json.tool custom_components/aquarium_light/translations/en.json)` : attendu, aucune différence.
- [ ] **Step 4 :** `git add -A && git commit -m "Version 2.0.0 : manifest, HACS, documentation"`
