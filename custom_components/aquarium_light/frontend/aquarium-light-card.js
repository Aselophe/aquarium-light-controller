// Carte Lovelace « Aquarium Light » : toute la lumière de l'aquarium sur une page.
// La courbe de la journée est une liste de « moments » (heure → %), réglables
// avec des boutons − / + ou au doigt sur le graphe. Livrée par l'intégration.

// card-logic.js est chargé avec le même ?v= que la carte : un navigateur ne
// garde jamais une ancienne logique en cache face à une nouvelle carte.
export const LOGIC_URL = new URL(`./card-logic.js${new URL(import.meta.url).search}`, import.meta.url).href;
const {
  DAY, toX, toY, toMinute, toValue, formatHM, roleColor, errorText,
  moments, setMoment, stepMoment, addMoment, removeMoment, dragMoment, newMoon,
} = await import(LOGIC_URL);

const HEIGHT = 210;
const PAD = 26; // marge haute et basse : les ronds ne cachent pas les heures
const HIT = 18; // rayon de prise d'un rond, en px
const PREVIEW_MS = 150;
const MOON = "moon";

const TEXT = {
  fr: {
    phase: { night: "nuit", sunrise: "lever en cours", day: "jour", siesta: "pause de midi", sunset: "coucher en cours", maintenance: "nettoyage", off: "allumage automatique arrêté" },
    roles: { white: "Blanc", blue: "Bleu", actinic: "Bleu profond", red: "Rouge", green: "Vert", uv: "UV", moon: "Lune" },
    now: "Maintenant", yes: "oui", no: "non",
    auto: "Allumage automatique", autoHelp: "Non : la lampe n'est plus pilotée, vous l'allumez et l'éteignez vous-même.",
    program: "Programme", newP: "Nouveau", rename: "Renommer", del: "Supprimer",
    newName: "Nom du nouveau programme", renameTo: "Nouveau nom", delAsk: (n) => `Supprimer le programme « ${n} » ?`,
    create: "Créer", ok: "Valider", cancel: "Annuler", confirmDel: "Oui, supprimer",
    curve: "Courbe de la journée", curveHelp: "Chaque moment donne une heure et une puissance. La lumière passe en douceur d'un moment au suivant. Touchez un rond ou une ligne pour le choisir.",
    hour: "Heure", power: "Puissance", addMoment: "+ Ajouter un moment", removeMoment: "Supprimer ce moment",
    noCurve: "Pas encore de courbe pour cette couleur : elle reste éteinte.", createCurve: "Créer sa courbe",
    night: "La nuit", moon: "Lumière de lune", moonMax: "maximum à la pleine lune",
    moonHelp: (i) => `Une faible lumière la nuit, qui suit la lune (ce soir : ${i} % éclairée).`,
    noMoon: "Pour une lumière de lune, une lampe doit avoir un canal réglé sur « Lune » (Paramètres → Appareils et services → Aquarium Light → la lampe → Reconfigurer).",
    general: "Puissance générale", generalHelp: "Réduit toute la courbe d'un coup, sans la modifier.",
    lamps: "Lampes", follows: "suit", followAquarium: "le programme de l'aquarium",
    clean: "Nettoyage", cleanHelp: "Lumière fixe pendant que vous nettoyez, puis le programme reprend tout seul.",
    cleanAt: "Lumière à", during: "pendant", minutes: "min", start: "Allumer", stop: "Arrêter",
    until: (t) => `Nettoyage en cours jusqu'à ${t}.`, untilStop: "Nettoyage en cours jusqu'à ce que vous l'arrêtiez.",
    unsaved: "Modifications non enregistrées", save: "Enregistrer", saving: "Enregistrement…", saved: "Enregistré.",
    readOnly: "Seul un administrateur peut modifier les réglages.",
    noAquarium: "Aucun aquarium trouvé. Ajoutez d'abord l'intégration Aquarium Light Controller.",
    loading: "Chargement…", aquarium: "Aquarium",
  },
  en: {
    phase: { night: "night", sunrise: "sunrise", day: "day", siesta: "midday break", sunset: "sunset", maintenance: "cleaning", off: "automatic switch-on stopped" },
    roles: { white: "White", blue: "Blue", actinic: "Deep blue", red: "Red", green: "Green", uv: "UV", moon: "Moon" },
    now: "Now", yes: "yes", no: "no",
    auto: "Automatic switch-on", autoHelp: "No: the lamp is no longer driven, you switch it on and off yourself.",
    program: "Program", newP: "New", rename: "Rename", del: "Delete",
    newName: "Name of the new program", renameTo: "New name", delAsk: (n) => `Delete the program “${n}”?`,
    create: "Create", ok: "OK", cancel: "Cancel", confirmDel: "Yes, delete",
    curve: "Light over the day", curveHelp: "Each moment gives a time and a power. The light moves gently from one moment to the next. Tap a dot or a line to pick it.",
    hour: "Time", power: "Power", addMoment: "+ Add a moment", removeMoment: "Delete this moment",
    noCurve: "No curve for this colour yet: it stays off.", createCurve: "Create its curve",
    night: "At night", moon: "Moonlight", moonMax: "maximum at full moon",
    moonHelp: (i) => `A faint light at night that follows the moon (tonight: ${i} % lit).`,
    noMoon: "For moonlight, a lamp needs a channel set to “Moon” (Settings → Devices & services → Aquarium Light → the lamp → Reconfigure).",
    general: "Overall power", generalHelp: "Lowers the whole curve at once without changing it.",
    lamps: "Lamps", follows: "follows", followAquarium: "the aquarium's program",
    clean: "Cleaning", cleanHelp: "Fixed light while you clean, then the program resumes by itself.",
    cleanAt: "Light at", during: "for", minutes: "min", start: "Switch on", stop: "Stop",
    until: (t) => `Cleaning until ${t}.`, untilStop: "Cleaning until you stop it.",
    unsaved: "Unsaved changes", save: "Save", saving: "Saving…", saved: "Saved.",
    readOnly: "Only an administrator can change the settings.",
    noAquarium: "No aquarium found. First add the Aquarium Light Controller integration.",
    loading: "Loading…", aquarium: "Aquarium",
  },
};

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const clone = (o) => JSON.parse(JSON.stringify(o));
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const SETTINGS = ["auto_enabled", "max_intensity", "maintenance_level", "maintenance_duration"];
const num = (v, lo, hi) => {
  const n = Math.round(Number(String(v).replace(",", ".")));
  return String(v).trim() !== "" && Number.isFinite(n) ? Math.min(hi, Math.max(lo, n)) : null;
};

const STYLE = `
  :host { display: block; }
  ha-card { padding: 14px; color: var(--primary-text-color); }
  section { border-top: 1px solid var(--divider-color, #ddd); padding: 12px 0 4px; }
  section:first-of-type { border-top: none; padding-top: 0; }
  h3 { margin: 0 0 6px; font-size: 1.05em; font-weight: 600; }
  .help { color: var(--secondary-text-color); font-size: .9em; margin: 2px 0 8px; }
  .title { font-size: 1.3em; font-weight: 600; }
  .now { font-size: 1.05em; margin: 4px 0 8px; }
  .row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 6px 0; }
  .grow { flex: 1 1 auto; }
  select, button, input { font: inherit; color: inherit; background: var(--card-background-color, #fff);
    border: 1px solid var(--divider-color, #ccc); border-radius: 10px; padding: 6px 10px; min-height: 40px; box-sizing: border-box; }
  button { cursor: pointer; }
  button.primary, button.on { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
  button.danger { color: var(--error-color, #db4437); }
  button:disabled, select:disabled { opacity: .5; cursor: default; }
  .seg { display: inline-flex; }
  .seg button { border-radius: 0; min-width: 56px; }
  .seg button:first-child { border-radius: 10px 0 0 10px; }
  .seg button:last-child { border-radius: 0 10px 10px 0; border-left: none; }
  .tabs { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 6px; }
  .tab { display: inline-flex; align-items: center; gap: 6px; border-radius: 20px; }
  .tab.sel { border: 2px solid var(--primary-text-color); font-weight: 600; }
  .dot { width: 12px; height: 12px; border-radius: 50%; display: inline-block; }
  svg { display: block; width: 100%; user-select: none; -webkit-user-select: none; touch-action: pan-y; }
  svg.editing { touch-action: none; }
  .grid { stroke: var(--divider-color, #ddd); stroke-width: 1; }
  .label { fill: var(--secondary-text-color); font-size: 11px; }
  .nowline { stroke: var(--primary-color); stroke-width: 2; stroke-dasharray: 4 3; }
  .num { font-size: 11px; font-weight: 700; fill: #fff; pointer-events: none; }
  .moment { display: grid; grid-template-columns: 30px 1fr 1fr 44px; gap: 6px; align-items: center;
    padding: 4px; border-radius: 10px; margin: 2px 0; }
  .moment.sel { background: var(--secondary-background-color, #f2f2f2); outline: 2px solid var(--primary-color); }
  .badge { width: 26px; height: 26px; border-radius: 50%; color: #fff; display: flex; align-items: center;
    justify-content: center; font-weight: 700; font-size: .85em; cursor: pointer; }
  .stepper { display: flex; align-items: center; gap: 4px; }
  .stepper button { min-width: 40px; padding: 4px; }
  .stepper input { width: 100%; min-width: 0; text-align: center; padding: 4px; }
  .colhead { display: grid; grid-template-columns: 30px 1fr 1fr 44px; gap: 6px; color: var(--secondary-text-color); font-size: .85em; }
  input[type=range] { flex: 1 1 160px; padding: 0; border: none; background: none; }
  input.small { width: 76px; text-align: center; }
  .err { color: var(--error-color, #db4437); font-size: .95em; margin: 6px 0; }
  .info { color: var(--primary-color); font-size: .95em; margin: 6px 0; }
  .bar { position: sticky; bottom: 0; background: var(--card-background-color, #fff); border-top: 2px solid var(--primary-color);
    padding: 10px 0 2px; margin-top: 8px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  [hidden] { display: none !important; }
  .readonly { color: var(--secondary-text-color); font-style: italic; margin: 4px 0 8px; }
`;

class AquariumLightCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._state = null;
    // tout ce qui attend « Enregistrer » : { name (programme d'origine), program, settings, base (réglages au départ) }
    this._draft = null;
    this._samples = null;
    this._role = null;
    this._sel = null; // heure du moment choisi
    this._form = null; // "create" | "rename" | "delete"
    this._error = null; // courbe refusée par l'aperçu : bloque « Enregistrer »
    this._errorParams = {};
    this._notice = null; // simple message (action refusée, erreur réseau) : ne bloque rien
    this._noticeParams = {};
    this._info = null;
    this._html = {}; // dernier contenu de chaque section : on ne reconstruit que ce qui change
    this._binds = {}; // valeurs des champs, posées hors du HTML (la saisie en cours n'est jamais écrasée)
    this._width = 600;
    this._drag = null;
    this._lastPreview = 0;
    this._previewTimer = null;
    this._saving = false;
    this._built = false;
  }

  static getConfigElement() {
    return document.createElement("aquarium-light-card-editor");
  }

  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    if (!config || typeof config !== "object") throw new Error("Configuration invalide / invalid configuration");
    const previous = this._config;
    this._config = { ...config };
    if (previous && (previous.aquarium || null) === (config.aquarium || null)) return;
    // autre aquarium (éditeur de carte, YAML) : on repart de zéro
    this._entryId = config.aquarium || null;
    this._state = null;
    this._draft = null;
    this._samples = null;
    this._error = null;
    this._notice = null;
    this._role = null;
    this._sel = null;
    this._form = null;
    if (previous && this._hass) this._init();
  }

  getCardSize() {
    return 12;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._init();
  }

  get _t() {
    const lang = String(this._hass?.language || "en").split("-")[0];
    return TEXT[lang] || TEXT.en;
  }

  get _canEdit() {
    return this._hass?.user?.is_admin !== false;
  }

  connectedCallback() {
    if (!this._built) this._build();
    this._timer = setInterval(() => this._hass && this.refresh(), 60000);
    this._ro = new ResizeObserver((entries) => {
      const width = Math.round(entries[0]?.contentRect?.width || 0);
      if (width > 100 && width !== this._width) {
        this._width = width;
        this._drawChart();
      }
    });
    this._ro.observe(this._chart);
    if (this._hass && this._state) this.refresh();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._ro?.disconnect();
  }

  async _init() {
    try {
      if (!this._entryId) {
        const r = await this._hass.callWS({ type: "aquarium_light/list" });
        this._entryId = r.aquariums[0]?.entry_id || null;
        this._empty = !this._entryId;
      }
      await this.refresh();
    } catch (e) {
      this._setNotice(e?.code || "not_loaded");
      this._render();
    }
  }

  // ------------------------------------------------------------- données
  async refresh() {
    if (!this._entryId) {
      this._render();
      return;
    }
    try {
      const state = await this._hass.callWS({ type: "aquarium_light/get", entry_id: this._entryId });
      this._state = state;
      if (this._draft === null) this._samples = state.samples;
      if (this._notice === "not_loaded") this._notice = null;
    } catch (e) {
      this._setNotice(e?.code || "not_loaded");
    }
    this._render();
  }

  get _activeProgram() {
    return this._state?.programs?.[this._state.active_program] || {};
  }

  get _program() {
    return this._draft ? this._draft.program : this._activeProgram;
  }

  get _savedSettings() {
    const s = this._state || {};
    return Object.fromEntries(SETTINGS.map((k) => [k, s[k]]));
  }

  get _settings() {
    return this._draft ? this._draft.settings : this._savedSettings;
  }

  get _dirty() {
    const d = this._draft;
    if (!d) return false;
    return !same(d.program, this._state?.programs?.[d.name] || {}) || SETTINGS.some((k) => d.settings[k] !== d.base[k]);
  }

  /** Couleurs réglables : celles des lampes (hors lune), sinon celles du programme. */
  get _roles() {
    const inUse = (this._state?.roles_in_use || []).filter((r) => r !== MOON);
    return inUse.length ? inUse : Object.keys(this._program).filter((r) => r !== MOON);
  }

  get _currentRole() {
    const roles = this._roles;
    if (!roles.includes(this._role)) this._role = roles[0] || null;
    return this._role;
  }

  _setError(code, params = {}) {
    this._error = code;
    this._errorParams = params;
    this._info = null;
  }

  _setNotice(code, params = {}) {
    this._notice = code;
    this._noticeParams = params;
    this._info = null;
  }

  _edit(change) {
    if (!this._canEdit || !this._state) return false;
    if (!this._draft) {
      const saved = this._savedSettings;
      this._draft = { name: this._state.active_program, program: clone(this._activeProgram), settings: { ...saved }, base: { ...saved } };
    }
    change(this._draft);
    this._info = null;
    this._notice = null;
    return true;
  }

  _editCurve(result, { preview = true } = {}) {
    if (result.error) {
      this._setNotice(result.error, { time: result.time });
      this._render();
      return undefined;
    }
    const role = this._currentRole;
    if (!this._edit((d) => { d.program = { ...d.program, [role]: result.curve }; })) return undefined;
    if (result.time !== undefined && result.time !== null) this._sel = result.time;
    this._error = null;
    this._render();
    return preview ? this._preview() : undefined;
  }

  async _preview(force = false) {
    if (!this._draft) return;
    const now = Date.now();
    if (!force && now - this._lastPreview < PREVIEW_MS) {
      clearTimeout(this._previewTimer);
      this._previewTimer = setTimeout(() => this._preview(true), PREVIEW_MS);
      return;
    }
    this._lastPreview = now;
    const program = this._draft.program;
    try {
      const r = await this._hass.callWS({ type: "aquarium_light/preview", entry_id: this._entryId, program });
      if (this._draft && this._draft.program === program) {
        this._samples = r.samples;
        this._error = null;
      }
    } catch (e) {
      if (this._draft && this._draft.program === program) this._setError(e?.code || "invalid_structure");
    }
    this._render();
  }

  // ------------------------------------------------------------- actions
  /** Toutes les actions de la carte passent par ici (boutons, champs, tests). */
  async _act(action, data = {}) {
    const editing = !["tab", "select", "form-cancel"].includes(action);
    if (editing && !this._canEdit) return undefined;
    const curve = this._program[this._currentRole];
    switch (action) {
      case "tab":
        this._role = data.role;
        this._sel = null;
        return this._render();
      case "select":
        this._sel = data.time;
        return this._render();
      case "step":
        return this._editCurve(stepMoment(curve, data.time, data.field, data.dir));
      case "time":
        return this._editCurve(setMoment(curve, data.time, { time: data.value }));
      case "value": {
        const v = num(data.value, 0, 100);
        if (v === null) return this._editCurve({ error: "invalid_intensity" });
        return this._editCurve(setMoment(curve, data.time, { value: v }));
      }
      case "remove":
        if (Object.keys(curve.points).length <= 1) return this._editCurve({ error: "empty_profile" });
        this._sel = null;
        return this._editCurve({ curve: removeMoment(curve, data.time) });
      case "add":
        return this._editCurve(addMoment(curve, this._sel));
      case "create-curve": {
        const source = Object.entries(this._program).find(([r, c]) => r !== MOON && c.mode === "points");
        const base = source ? clone(source[1]) : { mode: "points", interpolation: "smooth", points: { "10:00": 0, "11:00": 50, "19:00": 50, "20:00": 0 } };
        return this._editCurve({ curve: base });
      }
      case "moon":
        this._edit((d) => {
          const program = { ...d.program };
          if (data.value) program[MOON] = program[MOON] || newMoon();
          else delete program[MOON];
          d.program = program;
        });
        this._render();
        return this._preview(true);
      case "moon-level": {
        const v = num(data.value, 0, 100);
        if (v === null) return this._editCurve({ error: "invalid_intensity" });
        this._edit((d) => {
          const moon = { ...(d.program[MOON] || newMoon()), level: v };
          moon.min_level = Math.min(moon.min_level ?? 0, v);
          d.program = { ...d.program, [MOON]: moon };
        });
        this._render();
        return this._preview(true);
      }
      case "auto":
        this._edit((d) => { d.settings.auto_enabled = !!data.value; });
        return this._render();
      case "power": {
        const v = num(data.value, 0, 100);
        if (v !== null) this._edit((d) => { d.settings.max_intensity = v; });
        return this._render();
      }
      case "clean-level": {
        const v = num(data.value, 1, 100);
        if (v !== null) this._edit((d) => { d.settings.maintenance_level = v; });
        return this._render();
      }
      case "clean-duration": {
        const v = num(data.value, 0, 1440);
        if (v !== null) this._edit((d) => { d.settings.maintenance_duration = v; });
        return this._render();
      }
      case "clean-start": {
        const s = this._settings;
        return this._service("start_maintenance", { level: s.maintenance_level, duration_min: s.maintenance_duration });
      }
      case "clean-stop":
        return this._service("stop_maintenance");
      case "program":
        if (this._dirty) {
          this._setNotice("save_first");
          return this._render();
        }
        this._draft = null;
        this._sel = null;
        return this._service("set_program", { program: data.value });
      case "lamp-program":
        return this._ws({ type: "aquarium_light/lamp_program", lamp_id: data.lamp, program: data.value || null });
      case "form":
        if (this._dirty) {
          this._setNotice("save_first");
          return this._render();
        }
        this._form = data.form;
        this._formInit = true;
        this._notice = null;
        return this._render();
      case "form-cancel":
        this._form = null;
        return this._render();
      case "form-ok":
        if (this._dirty) {
          this._setNotice("save_first");
          return this._render();
        }
        return this._submitForm(data);
      case "save":
        return this._save();
      case "cancel":
        this._draft = null;
        this._error = null;
        this._notice = null;
        this._sel = null;
        this._samples = this._state?.samples || this._samples;
        this._render();
        return this.refresh();
      default:
        return undefined;
    }
  }

  async _submitForm({ name }) {
    const current = this._state.active_program;
    const kind = this._form;
    const msg =
      kind === "create" ? { type: "aquarium_light/program_create", name: name || "", copy_from: current }
        : kind === "rename" ? { type: "aquarium_light/program_rename", old: current, new: name || "" }
          : { type: "aquarium_light/program_delete", name: current };
    const result = await this._ws(msg, { reload: true });
    if (!result) return;
    this._form = null;
    if (kind === "create" && result.name) await this._service("set_program", { program: result.name });
    this._render();
  }

  async _ws(msg, { reload = false } = {}) {
    try {
      const result = await this._hass.callWS({ entry_id: this._entryId, ...msg });
      this._notice = null;
      if (reload) await this._waitLoaded();
      else await this.refresh();
      return result || {};
    } catch (e) {
      this._setNotice(e?.code || "unknown", { code: e?.code });
      if (e?.code === "unknown_program" || e?.code === "unknown_lamp") await this.refresh();
      this._render();
      return null;
    }
  }

  async _service(service, data = {}) {
    try {
      await this._hass.callService("aquarium_light", service, { aquarium: this._entryId, ...data });
      this._notice = null;
    } catch (e) {
      this._setNotice("unknown", { code: e?.message || e?.code });
    }
    this._render();
    setTimeout(() => this.refresh(), 400);
  }

  /** Après un enregistrement, l'aquarium se recharge : on attend qu'il réponde. */
  async _waitLoaded() {
    for (let i = 0; i < 10; i++) {
      await new Promise((r) => setTimeout(r, i ? 500 : 0));
      try {
        this._state = await this._hass.callWS({ type: "aquarium_light/get", entry_id: this._entryId });
        if (!this._draft) this._samples = this._state.samples;
        this._render();
        return;
      } catch (e) {
        if (e?.code !== "not_loaded") break;
      }
    }
    await this.refresh();
  }

  async _save() {
    if (!this._dirty || this._error || this._saving) return;
    this._saving = true;
    this._render();
    const draft = this._draft;
    // seulement ce que l'utilisateur a changé : un réglage modifié ailleurs entre-temps est gardé
    const changed = Object.fromEntries(SETTINGS.filter((k) => draft.settings[k] !== draft.base[k]).map((k) => [k, draft.settings[k]]));
    const saved = this._state.programs[draft.name];
    if (!saved) {
      this._saving = false;
      this._setNotice("unknown_program");
      this._render();
      return;
    }
    const programChanged = !same(draft.program, saved);
    try {
      if (Object.keys(changed).length) {
        await this._hass.callWS({ type: "aquarium_light/settings", entry_id: this._entryId, ...changed });
      }
      if (programChanged) {
        // toujours dans le programme d'où vient la modification
        await this._hass.callWS({ type: "aquarium_light/save", entry_id: this._entryId, name: draft.name, program: draft.program });
      }
      // l'état affiché devient celui enregistré, sans attendre le rechargement
      this._state = { ...this._state, ...changed, programs: { ...this._state.programs, [draft.name]: draft.program } };
      this._draft = null;
      this._error = null;
      this._info = "saved";
      this._saving = false;
      this._render();
      await this._waitLoaded();
    } catch (e) {
      this._saving = false;
      this._setNotice(e?.code || "unknown", { code: e?.code });
      this._render();
    }
  }

  // --------------------------------------------------------------- rendu
  _build() {
    this.shadowRoot.innerHTML = `<style>${STYLE}</style>
      <ha-card>
        <section class="head"></section>
        <section class="prog"></section>
        <section class="curve">
          <div class="curvehead"></div>
          <div class="chart"><svg xmlns="http://www.w3.org/2000/svg"></svg></div>
          <div class="moments"></div>
        </section>
        <section class="night"></section>
        <section class="power"></section>
        <section class="lamps"></section>
        <section class="clean"></section>
        <div class="bar" hidden></div>
      </ha-card>`;
    const root = this.shadowRoot;
    this._html = {};
    this._chart = root.querySelector(".chart");
    this._svg = root.querySelector("svg");
    const card = root.querySelector("ha-card");
    card.addEventListener("click", (e) => {
      const el = e.target.closest("[data-action]");
      if (!el || el.tagName === "SELECT" || el.tagName === "INPUT") return;
      const data = { ...el.dataset };
      if (data.dir) data.dir = Number(data.dir);
      if (data.value === "true" || data.value === "false") data.value = data.value === "true";
      if (data.action === "form-ok") data.name = root.querySelector("input.formname")?.value;
      this._act(data.action, data);
    });
    card.addEventListener("change", (e) => {
      const el = e.target.closest("[data-action]");
      if (!el || !("value" in el) || el.type === "time") return;
      this._act(el.dataset.action, { ...el.dataset, value: el.value });
    });
    // l'heure se valide en quittant le champ (ou Entrée) : taper « 17 » puis « 30 » ne coupe pas la saisie
    card.addEventListener("focusout", (e) => {
      const el = e.target;
      if (el.matches?.("input[type=time][data-action]") && el.value && el.value !== el.dataset.time) {
        this._act("time", { ...el.dataset, value: el.value });
      }
    });
    card.addEventListener("input", (e) => {
      if (e.target.matches("input[type=range]")) {
        const out = e.target.parentElement.querySelector("output");
        if (out) out.textContent = `${e.target.value} %`;
      }
    });
    card.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && e.target.matches("input.formname")) this._act("form-ok", { name: e.target.value });
      else if (e.key === "Enter" && e.target.matches("input[type=time]")) e.target.blur();
    });
    this._svg.addEventListener("pointerdown", (e) => this._onDown(e));
    this._svg.addEventListener("pointermove", (e) => this._onMove(e));
    this._svg.addEventListener("pointerup", (e) => this._onUp(e));
    this._svg.addEventListener("pointercancel", (e) => this._onUp(e));
    this._svg.addEventListener("contextmenu", (e) => e.preventDefault());
    this._built = true;
  }

  /** Remplace une section seulement si son contenu change (les boutons et la saisie restent en place). */
  _section(name, html) {
    const el = this.shadowRoot.querySelector(`.${name}`);
    if (!el) return;
    if (this._html[name] !== html) {
      el.innerHTML = html;
      this._html[name] = html;
    }
    el.hidden = !html;
  }

  /** Pose les valeurs des champs, sauf celui où l'on est en train d'écrire. */
  _syncInputs() {
    const root = this.shadowRoot;
    if (!root.querySelectorAll) return;
    const active = root.activeElement;
    for (const el of root.querySelectorAll("[data-key]")) {
      const v = this._binds[el.dataset.key];
      if (v === undefined) continue;
      if (el.tagName === "OUTPUT") el.textContent = `${v} %`;
      else if (el !== active && el.value !== String(v)) el.value = String(v);
    }
    if (this._formInit) {
      this._formInit = false;
      const input = root.querySelector("input.formname");
      if (input) {
        input.value = this._form === "rename" ? this._state?.active_program || "" : "";
        input.focus?.();
      }
    }
  }

  _render() {
    if (!this._built) this._build();
    const t = this._t;
    const st = this._state;
    if (!st) {
      const msg = this._empty ? t.noAquarium : this._notice ? this._noticeText() : t.loading;
      this._section("head", `<div class="title">Aquarium Light</div><div class="help">${esc(msg)}</div>`);
      for (const s of ["prog", "curvehead", "moments", "night", "power", "lamps", "clean"]) this._section(s, "");
      return;
    }
    const edit = this._canEdit;
    const dis = edit ? "" : "disabled";
    const s = this._settings;

    // en-tête
    const phase = t.phase[st.phase] || st.phase || "";
    this._section("head", `
      <div class="title">${esc(st.title)}</div>
      <div class="now">${esc(t.now)} : <b>${esc(st.level_now)} %</b> · ${esc(phase)}</div>
      ${edit ? "" : `<div class="readonly">${esc(t.readOnly)}</div>`}
      <div class="row"><span class="grow">${esc(t.auto)}</span>${this._yesNo("auto", s.auto_enabled, dis)}</div>
      ${s.auto_enabled ? "" : `<div class="help">${esc(t.autoHelp)}</div>`}`);

    // programme
    const programs = Object.keys(st.programs);
    let form = "";
    if (this._form === "create" || this._form === "rename") {
      form = `<div class="row"><input class="formname grow" placeholder="${esc(this._form === "create" ? t.newName : t.renameTo)}">
        <button class="primary" data-action="form-ok">${esc(this._form === "create" ? t.create : t.ok)}</button>
        <button data-action="form-cancel">${esc(t.cancel)}</button></div>`;
    } else if (this._form === "delete") {
      form = `<div class="row"><span class="grow">${esc(t.delAsk(st.active_program))}</span>
        <button class="danger" data-action="form-ok">${esc(t.confirmDel)}</button>
        <button data-action="form-cancel">${esc(t.cancel)}</button></div>`;
    }
    this._section("prog", `
      <h3>${esc(t.program)}</h3>
      <div class="row">
        <select class="grow" data-action="program" ${dis}>
          ${programs.map((p) => `<option value="${esc(p)}" ${p === st.active_program ? "selected" : ""}>${esc(p)}</option>`).join("")}
        </select>
        ${edit ? `<button data-action="form" data-form="create">${esc(t.newP)}</button>
        <button data-action="form" data-form="rename">${esc(t.rename)}</button>
        <button data-action="form" data-form="delete" ${programs.length <= 1 ? "disabled" : ""}>${esc(t.del)}</button>` : ""}
      </div>${form}`);

    // courbe
    const roles = this._roles;
    const role = this._currentRole;
    const tabs = roles.length > 1 ? `<div class="tabs">${roles.map((r) => `
      <button class="tab ${r === role ? "sel" : ""}" data-action="tab" data-role="${esc(r)}">
        <span class="dot" style="background:${roleColor(r)}"></span>${esc(t.roles[r] || r)}</button>`).join("")}</div>` : "";
    this._section("curvehead", `<h3>${esc(t.curve)}</h3><div class="help">${esc(t.curveHelp)}</div>${tabs}`);
    this._renderMoments();
    this._drawChart();

    // nuit
    const hasMoonChannel = (st.roles_in_use || []).includes(MOON);
    const moon = this._program[MOON];
    this._section("night", `<h3>${esc(t.night)}</h3>${hasMoonChannel ? `
      <div class="help">${esc(t.moonHelp(st.moon?.illumination ?? 0))}</div>
      <div class="row"><span class="grow">${esc(t.moon)}</span>${this._yesNo("moon", !!moon, dis)}</div>
      ${moon ? `<div class="row"><span class="grow">${esc(t.moonMax)}</span>
        <input class="small" type="number" min="0" max="100" step="1" inputmode="numeric" data-action="moon-level" data-key="moon-level" ${dis}> %</div>` : ""}`
      : `<div class="help">${esc(t.noMoon)}</div>`}`);

    // puissance générale
    this._section("power", `<h3>${esc(t.general)}</h3><div class="help">${esc(t.generalHelp)}</div>
      <div class="row"><input type="range" min="0" max="100" step="5" data-action="power" data-key="power" ${dis}>
        <output data-key="power-text"></output></div>`);

    // lampes (seulement s'il y en a plusieurs)
    const lamps = st.lamps || [];
    this._section("lamps", lamps.length > 1 ? `<h3>${esc(t.lamps)}</h3>${lamps.map((l) => `
      <div class="row"><span class="grow">${esc(l.name)} ${esc(t.follows)}</span>
        <select data-action="lamp-program" data-lamp="${esc(l.lamp_id)}" ${dis}>
          <option value="" ${l.program ? "" : "selected"}>${esc(t.followAquarium)}</option>
          ${programs.map((p) => `<option value="${esc(p)}" ${p === l.program ? "selected" : ""}>${esc(p)}</option>`).join("")}
        </select></div>`).join("")}` : "");

    // nettoyage
    const active = st.maintenance?.active;
    const until = st.maintenance?.until ? new Date(st.maintenance.until) : null;
    const untilText = active ? (until ? t.until(formatHM(until.getHours() * 60 + until.getMinutes())) : t.untilStop) : "";
    this._section("clean", `<h3>🧽 ${esc(t.clean)}</h3><div class="help">${esc(t.cleanHelp)}</div>
      <div class="row">${esc(t.cleanAt)}
        <input class="small" type="number" min="1" max="100" inputmode="numeric" data-action="clean-level" data-key="clean-level" ${dis}> %
        ${esc(t.during)}
        <input class="small" type="number" min="0" max="1440" inputmode="numeric" data-action="clean-duration" data-key="clean-duration" ${dis}> ${esc(t.minutes)}
        <span class="grow"></span>
        ${active ? `<button class="on" data-action="clean-stop" ${dis}>${esc(t.stop)}</button>`
          : `<button class="primary" data-action="clean-start" ${dis}>${esc(t.start)}</button>`}
      </div>${untilText ? `<div class="info">${esc(untilText)}</div>` : ""}`);

    // valeurs des champs (hors HTML)
    Object.assign(this._binds, {
      "moon-level": moon?.level,
      power: s.max_intensity,
      "power-text": s.max_intensity,
      "clean-level": s.maintenance_level,
      "clean-duration": s.maintenance_duration,
    });

    // barre d'enregistrement
    const message = this._error ? `<div class="err grow">${esc(this._errorText())}</div>`
      : this._notice ? `<div class="err grow">${esc(this._noticeText())}</div>`
        : this._info === "saved" ? `<div class="info grow">${esc(t.saved)}</div>` : "";
    this._section("bar", this._dirty ? `${message}<span class="grow">${esc(t.unsaved)}</span>
        <button data-action="cancel">${esc(t.cancel)}</button>
        <button class="primary" data-action="save" ${this._error || this._saving ? "disabled" : ""}>${esc(this._saving ? t.saving : t.save)}</button>`
      : message);
    this._syncInputs();
  }

  _noticeText() {
    return errorText(this._notice, this._hass?.language, { ...this._noticeParams, code: this._noticeParams.code || this._notice });
  }

  _errorText() {
    return errorText(this._error, this._hass?.language, { ...this._errorParams, code: this._errorParams.code || this._error });
  }

  _yesNo(action, value, dis) {
    const t = this._t;
    return `<span class="seg">
      <button class="${value ? "on" : ""}" data-action="${action}" data-value="true" ${dis}>${esc(t.yes)}</button>
      <button class="${value ? "" : "on"}" data-action="${action}" data-value="false" ${dis}>${esc(t.no)}</button></span>`;
  }

  _renderMoments() {
    this._section("moments", this._momentsHtml());
  }

  /** Liste des moments. Heures et puissances n'y figurent pas : elles sont posées par _syncInputs. */
  _momentsHtml() {
    const t = this._t;
    const role = this._currentRole;
    const curve = role && this._program[role];
    if (!role) return "";
    if (!curve) {
      return `<div class="help">${esc(t.noCurve)}</div>
        ${this._canEdit ? `<button class="primary" data-action="create-curve">${esc(t.createCurve)}</button>` : ""}`;
    }
    if (curve.mode !== "points") return "";
    const dis = this._canEdit ? "" : "disabled";
    const color = roleColor(role);
    const list = moments(curve);
    for (const m of list) {
      this._binds[`t:${m.time}`] = m.time;
      this._binds[`v:${m.time}`] = m.value;
    }
    const rows = list.map((m, i) => `
      <div class="moment ${m.time === this._sel ? "sel" : ""}">
        <span class="badge" style="background:${color}" data-action="select" data-time="${m.time}">${i + 1}</span>
        <span class="stepper">
          <button data-action="step" data-time="${m.time}" data-field="time" data-dir="-1" ${dis} aria-label="−5 min">−</button>
          <input type="time" data-action="time" data-time="${m.time}" data-key="t:${m.time}" ${dis}>
          <button data-action="step" data-time="${m.time}" data-field="time" data-dir="1" ${dis} aria-label="+5 min">+</button>
        </span>
        <span class="stepper">
          <button data-action="step" data-time="${m.time}" data-field="value" data-dir="-1" ${dis} aria-label="−5 %">−</button>
          <input type="number" min="0" max="100" step="any" inputmode="decimal" data-action="value" data-time="${m.time}" data-key="v:${m.time}" ${dis}>
          <button data-action="step" data-time="${m.time}" data-field="value" data-dir="1" ${dis} aria-label="+5 %">+</button>
        </span>
        ${this._canEdit ? `<button class="danger" data-action="remove" data-time="${m.time}" title="${esc(t.removeMoment)}" aria-label="${esc(t.removeMoment)}">🗑</button>` : "<span></span>"}
      </div>`).join("");
    return `
      <div class="colhead"><span>n°</span><span>${esc(t.hour)}</span><span>${esc(t.power)} (%)</span><span></span></div>
      ${rows}
      ${this._canEdit ? `<div class="row"><button data-action="add">${esc(t.addMoment)}</button></div>` : ""}`;
  }

  _drawChart() {
    const svg = this._svg;
    if (!svg) return;
    const W = this._width;
    svg.setAttribute("viewBox", `0 0 ${W} ${HEIGHT}`);
    svg.setAttribute("height", HEIGHT);
    // pas de bandes vides : un pixel à l'écran = une unité du viewBox, le pointage reste exact
    svg.setAttribute("preserveAspectRatio", "none");
    const editCurve = this._program[this._currentRole];
    // au doigt : glisser un rond vers le haut ou le bas ne fait pas défiler la page
    svg.classList.toggle("editing", this._canEdit && editCurve?.mode === "points");
    const parts = [];
    for (let m = 0; m <= DAY; m += 180) {
      const x = toX(m, W);
      parts.push(`<line class="grid" x1="${x}" x2="${x}" y1="${PAD}" y2="${HEIGHT - PAD}"/>`);
      if (m < DAY) parts.push(`<text class="label" x="${x + 3}" y="${HEIGHT - 4}">${String(m / 60).padStart(2, "0")}h</text>`);
    }
    for (const v of [0, 50, 100]) {
      const y = toY(v, HEIGHT, PAD);
      parts.push(`<line class="grid" x1="0" x2="${W}" y1="${y}" y2="${y}" opacity=".5"/><text class="label" x="2" y="${y - 3}">${v}%</text>`);
    }
    const role = this._currentRole;
    const shown = new Set(this._roles);
    if ((this._state?.roles_in_use || []).includes(MOON)) shown.add(MOON);
    const samples = this._samples || {};
    const dashed = this._error && this._draft ? `stroke-dasharray="6 4"` : "";
    for (const [r, pts] of Object.entries(samples)) {
      if (!shown.has(r)) continue;
      const path = pts.map(([m, v]) => `${toX(m, W).toFixed(1)},${toY(v, HEIGHT, PAD).toFixed(1)}`).join(" ");
      const color = roleColor(r);
      if (r === MOON) {
        const base = toY(0, HEIGHT, PAD);
        parts.push(`<polygon points="0,${base} ${path} ${W},${base}" fill="${color}" opacity=".3"/>`);
        continue;
      }
      parts.push(`<polyline points="${path}" fill="none" stroke="${color}" stroke-width="${r === role ? 3 : 1.5}"
        opacity="${r === role ? 1 : 0.6}" stroke-linejoin="round" ${dashed}/>`);
    }
    if (this._state) {
      const x = toX(this._state.now_minute, W);
      parts.push(`<line class="nowline" x1="${x}" x2="${x}" y1="${PAD - 8}" y2="${HEIGHT - PAD}"/>`);
    }
    const curve = role && this._program[role];
    if (curve?.mode === "points") {
      const color = roleColor(role);
      moments(curve).forEach((m, i) => {
        const x = toX(m.minute, W);
        const y = toY(m.value, HEIGHT, PAD);
        const sel = m.time === this._sel;
        parts.push(`<circle cx="${x}" cy="${y}" r="${HIT}" fill="transparent"/>`);
        parts.push(`<circle cx="${x}" cy="${y}" r="${sel ? 12 : 10}" fill="${color}" stroke="${sel ? "var(--primary-text-color)" : "var(--card-background-color, #fff)"}" stroke-width="${sel ? 3 : 2}"/>`);
        parts.push(`<text class="num" x="${x}" y="${y + 4}" text-anchor="middle">${i + 1}</text>`);
      });
    }
    svg.innerHTML = parts.join("");
  }

  // ------------------------------------------------------------ gestes
  _local(e) {
    const r = this._svg.getBoundingClientRect();
    return {
      x: (e.clientX - r.left) * (this._width / (r.width || this._width)),
      y: (e.clientY - r.top) * (HEIGHT / (r.height || HEIGHT)),
    };
  }

  _hit(p) {
    const curve = this._program[this._currentRole];
    if (curve?.mode !== "points") return null;
    let best = null;
    let bestD = HIT;
    for (const m of moments(curve)) {
      const d = Math.hypot(toX(m.minute, this._width) - p.x, toY(m.value, HEIGHT, PAD) - p.y);
      if (d <= bestD) {
        best = m;
        bestD = d;
      }
    }
    return best;
  }

  _onDown(e) {
    if (e.button !== undefined && e.button !== 0) return;
    const hit = this._hit(this._local(e));
    if (!hit) return;
    e.preventDefault();
    this._sel = hit.time;
    if (this._canEdit) {
      this._svg.setPointerCapture?.(e.pointerId);
      this._drag = { time: hit.time, start: this._local(e), moved: false };
    }
    this._render();
  }

  _onMove(e) {
    if (!this._drag) return;
    const p = this._local(e);
    if (!this._drag.moved && Math.hypot(p.x - this._drag.start.x, p.y - this._drag.start.y) < 4) return;
    this._drag.moved = true;
    const role = this._currentRole;
    const r = dragMoment(this._program[role], this._drag.time, toMinute(p.x, this._width), toValue(p.y, HEIGHT, PAD));
    this._edit((d) => { d.program = { ...d.program, [role]: r.curve }; });
    this._drag.time = r.time;
    this._sel = r.time;
    this._error = null;
    this._drawChart();
    this._renderMoments();
    this._syncInputs();
    this._preview();
  }

  _onUp(e) {
    if (!this._drag) return;
    this._svg.releasePointerCapture?.(e.pointerId);
    const moved = this._drag.moved;
    this._drag = null;
    if (moved) {
      this._render();
      this._preview(true);
    }
  }
}

class AquariumLightCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._aquariums = [];
  }

  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      hass.callWS({ type: "aquarium_light/list" }).then((r) => {
        this._aquariums = r.aquariums;
        this._render();
      }).catch(() => {});
    }
  }

  _render() {
    const lang = String(this._hass?.language || "en").split("-")[0];
    const t = TEXT[lang] || TEXT.en;
    const current = this._config?.aquarium || "";
    this.shadowRoot.innerHTML = `
      <label style="display:flex;flex-direction:column;gap:4px">${esc(t.aquarium)}
        <select style="font:inherit;padding:6px">
          ${this._aquariums.map((a) => `<option value="${esc(a.entry_id)}" ${a.entry_id === current ? "selected" : ""}>${esc(a.title)}</option>`).join("")}
        </select>
      </label>`;
    this.shadowRoot.querySelector("select")?.addEventListener("change", (e) => {
      this._config = { ...this._config, aquarium: e.target.value };
      this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }));
    });
  }
}

if (!customElements.get("aquarium-light-card")) customElements.define("aquarium-light-card", AquariumLightCard);
if (!customElements.get("aquarium-light-card-editor")) customElements.define("aquarium-light-card-editor", AquariumLightCardEditor);

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "aquarium-light-card")) {
  window.customCards.push({
    type: "aquarium-light-card",
    name: "Aquarium Light",
    description: "Toute la lumière de l'aquarium sur une page / All aquarium light settings on one page.",
    preview: false,
  });
}
