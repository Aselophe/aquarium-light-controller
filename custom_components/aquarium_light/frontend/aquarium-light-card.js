// Carte Lovelace « Aquarium Light » : courbes de la journée et réglage par glissement.
// Livrée et enregistrée par l'intégration aquarium_light. Aucune dépendance.

// card-logic.js est chargé avec le même ?v= que la carte : un navigateur ne
// garde jamais une ancienne logique en cache face à une nouvelle carte.
export const LOGIC_URL = new URL(`./card-logic.js${new URL(import.meta.url).search}`, import.meta.url).href;
const {
  DAY, toX, toY, toMinute, toValue, snapMinute, snapValue, formatHM,
  handlesFor, applyDrag, addPoint, removePoint, roleColor, errorText,
} = await import(LOGIC_URL);

const HEIGHT = 220;
const PAD = 16;
const HIT = 16; // rayon de prise d'une poignée, en px (zone de 32 px)
const PREVIEW_MS = 150;
const LONG_PRESS_MS = 500;

const TEXT = {
  fr: {
    phase: { night: "Nuit", sunrise: "Lever", day: "Jour", siesta: "Sieste", sunset: "Coucher", maintenance: "Maintenance", off: "Cycle arrêté" },
    roles: { white: "Blanc", blue: "Bleu", actinic: "Actinique", red: "Rouge", green: "Vert", uv: "UV", moon: "Lune" },
    maintenance: "Maintenance", save: "Enregistrer", cancel: "Annuler", saving: "Enregistrement…",
    hint: "Touchez une couleur pour modifier sa courbe.",
    sunrise: "Lever", sunset: "Coucher", ramp: "Transition", max: "Max", siesta: "Sieste",
    points: (n) => `${n} point(s) — touchez le graphe pour en ajouter, appui long ou double-clic pour en supprimer.`,
    moon: (l) => `Lune : ${l} % à la pleine lune.`,
    noAquarium: "Aucun aquarium trouvé. Ajoutez l'intégration Aquarium Light Controller.",
    aquarium: "Aquarium",
  },
  en: {
    phase: { night: "Night", sunrise: "Sunrise", day: "Day", siesta: "Siesta", sunset: "Sunset", maintenance: "Maintenance", off: "Cycle stopped" },
    roles: { white: "White", blue: "Blue", actinic: "Actinic", red: "Red", green: "Green", uv: "UV", moon: "Moon" },
    maintenance: "Maintenance", save: "Save", cancel: "Cancel", saving: "Saving…",
    hint: "Tap a colour to edit its curve.",
    sunrise: "Sunrise", sunset: "Sunset", ramp: "Transition", max: "Max", siesta: "Siesta",
    points: (n) => `${n} point(s) — tap the chart to add one, long press or double-click to remove.`,
    moon: (l) => `Moon: ${l} % at full moon.`,
    noAquarium: "No aquarium found. Add the Aquarium Light Controller integration.",
    aquarium: "Aquarium",
  },
};

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const clone = (o) => JSON.parse(JSON.stringify(o));

const STYLE = `
  :host { display: block; }
  ha-card { padding: 12px 12px 8px; color: var(--primary-text-color); }
  .head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 8px; }
  .title { font-size: 1.2em; font-weight: 500; flex: 1 1 auto; }
  .badge { font-size: .9em; color: var(--secondary-text-color); }
  select, button { font: inherit; color: inherit; background: var(--card-background-color, #fff);
    border: 1px solid var(--divider-color, #ccc); border-radius: 8px; padding: 6px 10px; min-height: 36px; }
  button { cursor: pointer; }
  button.on { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
  button.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
  button:disabled { opacity: .5; cursor: default; }
  .chart { position: relative; }
  svg { display: block; width: 100%; user-select: none; -webkit-user-select: none; }
  svg.editing { touch-action: none; }
  .grid { stroke: var(--divider-color, #ddd); stroke-width: 1; }
  .label { fill: var(--secondary-text-color); font-size: 11px; }
  .now { stroke: var(--primary-color); stroke-width: 2; stroke-dasharray: 4 3; }
  .tip { position: absolute; top: 4px; right: 4px; padding: 2px 8px; border-radius: 6px; font-size: .85em;
    background: var(--primary-color); color: var(--text-primary-color, #fff); display: none; }
  .legend { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0 4px; }
  .chip { display: inline-flex; align-items: center; gap: 6px; padding: 6px 10px; border-radius: 16px; cursor: pointer;
    border: 2px solid transparent; background: var(--secondary-background-color, #f3f3f3); min-height: 32px; }
  .chip.sel { border-color: var(--primary-text-color); }
  .chip.dim { opacity: .45; }
  .dot { width: 12px; height: 12px; border-radius: 50%; }
  .info { font-size: .9em; color: var(--secondary-text-color); min-height: 1.4em; }
  .bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 8px; }
  .bar .err { color: var(--error-color, #db4437); flex: 1 1 100%; font-size: .9em; }
  .bar .spacer { flex: 1 1 auto; }
`;

class AquariumLightCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._state = null;
    this._draft = null;
    this._samples = null;
    this._selectedRole = null;
    this._error = null;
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
    this._selectedRole = null;
    if (previous && this._hass) this._init();
  }

  getCardSize() {
    return 6;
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

  connectedCallback() {
    if (!this._built) this._build();
    this._timer = setInterval(() => this._hass && this.refresh(), 60000);
    // largeur réelle du cadre du graphe : le viewBox suit les pixels à l'écran
    this._ro = new ResizeObserver((entries) => {
      const width = Math.round(entries[0]?.contentRect?.width || 0);
      if (width > 100 && width !== this._width) {
        this._width = width;
        this._render();
      }
    });
    this._ro.observe(this._chart);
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
      }
      await this.refresh();
    } catch (e) {
      this._error = e?.code || "not_loaded";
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
      if (this._draft === null) {
        this._samples = state.samples;
        this._error = null;
        if (this._selectedRole && !(this._selectedRole in (state.programs[state.active_program] || {}))) {
          this._selectedRole = null;
        }
      }
    } catch (e) {
      this._error = e?.code || "not_loaded";
    }
    this._render();
  }

  get _program() {
    if (this._draft) return this._draft.program;
    return this._state?.programs?.[this._state.active_program] || {};
  }

  _ensureDraft() {
    if (!this._draft && this._state) {
      this._draft = { name: this._state.active_program, program: clone(this._program) };
    }
  }

  _setCurve(role, curve) {
    this._ensureDraft();
    this._draft.program[role] = curve;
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
      this._error = e?.code || "invalid_structure";
    }
    this._render();
  }

  async _save() {
    if (!this._draft || this._error) return;
    this._saving = true;
    this._render();
    try {
      await this._hass.callWS({ type: "aquarium_light/save", entry_id: this._entryId, name: this._draft.name, program: this._draft.program });
      this._draft = null;
      this._error = null;
      setTimeout(() => this.refresh(), 1000);
    } catch (e) {
      this._error = e?.code || "invalid_structure";
    }
    this._saving = false;
    this._render();
  }

  _cancel() {
    this._draft = null;
    this._error = null;
    this.refresh();
  }

  async _service(service, data = {}) {
    await this._hass.callService("aquarium_light", service, { aquarium: this._entryId, ...data });
    setTimeout(() => this.refresh(), 500);
  }

  // --------------------------------------------------------------- rendu
  _build() {
    this.shadowRoot.innerHTML = `<style>${STYLE}</style>
      <ha-card>
        <div class="head"></div>
        <div class="chart"><svg xmlns="http://www.w3.org/2000/svg"></svg><div class="tip"></div></div>
        <div class="legend"></div>
        <div class="info"></div>
        <div class="bar"></div>
      </ha-card>`;
    const root = this.shadowRoot;
    this._chart = root.querySelector(".chart");
    this._svg = root.querySelector("svg");
    this._tip = root.querySelector(".tip");
    root.querySelector(".head").addEventListener("change", (e) => {
      if (e.target.matches("select.program")) this._service("set_program", { program: e.target.value });
    });
    root.querySelector(".head").addEventListener("click", (e) => {
      if (e.target.closest("button.maint")) {
        this._service(this._state?.maintenance?.active ? "stop_maintenance" : "start_maintenance");
      }
    });
    root.querySelector(".legend").addEventListener("click", (e) => {
      const chip = e.target.closest("[data-role]");
      if (!chip) return;
      this._selectedRole = this._selectedRole === chip.dataset.role ? null : chip.dataset.role;
      this._render();
    });
    root.querySelector(".bar").addEventListener("click", (e) => {
      if (e.target.closest("button.save")) this._save();
      if (e.target.closest("button.cancel")) this._cancel();
    });
    this._svg.addEventListener("pointerdown", (e) => this._onDown(e));
    this._svg.addEventListener("pointermove", (e) => this._onMove(e));
    this._svg.addEventListener("pointerup", (e) => this._onUp(e));
    this._svg.addEventListener("pointercancel", (e) => this._onUp(e));
    this._svg.addEventListener("dblclick", (e) => this._onDouble(e));
    this._built = true;
  }

  _render() {
    if (!this._built) this._build();
    const t = this._t;
    const root = this.shadowRoot;
    const st = this._state;
    if (!st) {
      root.querySelector(".head").innerHTML = `<div class="title">${esc(this._entryId ? errorText(this._error || "not_loaded", this._hass?.language) : t.noAquarium)}</div>`;
      return;
    }
    const programs = Object.keys(st.programs);
    const maint = st.maintenance?.active;
    root.querySelector(".head").innerHTML = `
      <div class="title">${esc(st.title)}</div>
      <select class="program" ${this._draft ? "disabled" : ""}>
        ${programs.map((p) => `<option value="${esc(p)}" ${p === st.active_program ? "selected" : ""}>${esc(p)}</option>`).join("")}
      </select>
      <span class="badge">${esc(t.phase[st.phase] || st.phase || "")}</span>
      <span class="badge">🌙 ${esc(st.moon?.illumination ?? "")} %</span>
      <button class="maint ${maint ? "on" : ""}">🔧 ${esc(t.maintenance)}</button>`;

    const program = this._program;
    const inUse = new Set(st.roles_in_use || []);
    root.querySelector(".legend").innerHTML = Object.keys(program).map((role) => `
      <span class="chip ${role === this._selectedRole ? "sel" : ""} ${inUse.has(role) ? "" : "dim"}" data-role="${esc(role)}">
        <span class="dot" style="background:${roleColor(role)}"></span>${esc(t.roles[role] || role)}
      </span>`).join("");

    root.querySelector(".info").textContent = this._infoText();

    const bar = root.querySelector(".bar");
    bar.innerHTML = this._draft ? `
      ${this._error ? `<span class="err">${esc(errorText(this._error, this._hass?.language))}</span>` : ""}
      <span class="spacer"></span>
      <button class="cancel">${esc(t.cancel)}</button>
      <button class="save primary" ${this._error || this._saving ? "disabled" : ""}>${esc(this._saving ? t.saving : t.save)}</button>`
      : (this._error ? `<span class="err">${esc(errorText(this._error, this._hass?.language))}</span>` : "");

    this._drawChart();
  }

  _infoText() {
    const t = this._t;
    const role = this._selectedRole;
    const curve = role && this._program[role];
    if (!curve) return t.hint;
    if (curve.mode === "simple") {
      let s = `${t.sunrise} ${curve.sunrise} · ${t.sunset} ${curve.sunset} · ${t.ramp} ${curve.ramp_min} min · ${t.max} ${curve.peak} %`;
      if (curve.siesta) s += ` · ${t.siesta} ${curve.siesta.start}–${curve.siesta.end} (${curve.siesta.level} %)`;
      return s;
    }
    if (curve.mode === "points") return t.points(Object.keys(curve.points).length);
    if (curve.mode === "night") return t.moon(curve.level);
    return "";
  }

  _handles() {
    const role = this._selectedRole;
    const curve = role && this._program[role];
    if (!curve) return [];
    const handles = handlesFor(curve);
    if (curve.mode === "night") {
      // poignée placée au milieu de la nuit, d'après la courbe affichée
      const samples = this._samples?.[role] || [];
      const lit = samples.filter(([, v]) => v > 0);
      const mid = lit.length ? lit[Math.floor(lit.length / 2)][0] : 0;
      return handles.map((h) => ({ ...h, minute: mid }));
    }
    return handles;
  }

  _drawChart() {
    const W = this._width;
    const svg = this._svg;
    svg.setAttribute("viewBox", `0 0 ${W} ${HEIGHT}`);
    svg.setAttribute("height", HEIGHT);
    // pas de bandes vides : un pixel à l'écran = une unité du viewBox, le pointage reste exact
    svg.setAttribute("preserveAspectRatio", "none");
    svg.classList.toggle("editing", !!this._selectedRole);
    const parts = [];
    for (let m = 0; m <= DAY; m += 180) {
      const x = toX(m, W);
      parts.push(`<line class="grid" x1="${x}" x2="${x}" y1="${PAD}" y2="${HEIGHT - PAD}"/>`);
      if (m < DAY) parts.push(`<text class="label" x="${x + 3}" y="${HEIGHT - 3}">${String(m / 60).padStart(2, "0")}h</text>`);
    }
    for (const v of [0, 50, 100]) {
      const y = toY(v, HEIGHT, PAD);
      parts.push(`<line class="grid" x1="0" x2="${W}" y1="${y}" y2="${y}" opacity=".5"/><text class="label" x="2" y="${y - 2}">${v}%</text>`);
    }
    const samples = this._samples || {};
    const dashed = this._error && this._draft ? `stroke-dasharray="6 4"` : "";
    for (const [role, pts] of Object.entries(samples)) {
      const path = pts.map(([m, v]) => `${toX(m, W).toFixed(1)},${toY(v, HEIGHT, PAD).toFixed(1)}`).join(" ");
      const color = roleColor(role);
      if (role === "moon") {
        const base = toY(0, HEIGHT, PAD);
        parts.push(`<polygon points="0,${base} ${path} ${W},${base}" fill="${color}" opacity=".25"/>`);
      }
      const width = role === this._selectedRole ? 3 : 1.5;
      parts.push(`<polyline points="${path}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linejoin="round" ${dashed}/>`);
    }
    if (this._state) {
      const x = toX(this._state.now_minute, W);
      parts.push(`<line class="now" x1="${x}" x2="${x}" y1="${PAD - 6}" y2="${HEIGHT - PAD}"/>`);
    }
    const color = roleColor(this._selectedRole);
    for (const h of this._handles()) {
      const x = toX(h.minute, W);
      const y = toY(h.value, HEIGHT, PAD);
      parts.push(`<circle cx="${x}" cy="${y}" r="${HIT}" fill="transparent"/>`);
      parts.push(`<circle cx="${x}" cy="${y}" r="7" fill="${color}" stroke="var(--card-background-color, #fff)" stroke-width="2"/>`);
    }
    svg.innerHTML = parts.join("");
  }

  // ------------------------------------------------------------ gestes
  _local(e) {
    const r = this._svg.getBoundingClientRect();
    const sx = this._width / (r.width || this._width);
    const sy = HEIGHT / (r.height || HEIGHT);
    return { x: (e.clientX - r.left) * sx, y: (e.clientY - r.top) * sy };
  }

  _hit(p) {
    let best = null;
    let bestD = HIT;
    for (const h of this._handles()) {
      const d = Math.hypot(toX(h.minute, this._width) - p.x, toY(h.value, HEIGHT, PAD) - p.y);
      if (d <= bestD) {
        best = h;
        bestD = d;
      }
    }
    return best;
  }

  _onDown(e) {
    const role = this._selectedRole;
    const curve = role && this._program[role];
    if (!curve) return;
    const p = this._local(e);
    const handle = this._hit(p);
    if (handle) {
      e.preventDefault();
      this._svg.setPointerCapture?.(e.pointerId);
      this._drag = { id: handle.id, axis: handle.axis, start: p, moved: false, handle };
      if (curve.mode === "points") {
        this._longPress = setTimeout(() => {
          if (this._drag && !this._drag.moved) {
            this._setCurve(role, removePoint(this._program[role], handle.id.slice(2)));
            this._drag = null;
            this._render();
            this._preview(true);
          }
        }, LONG_PRESS_MS);
      }
    } else if (curve.mode === "points") {
      e.preventDefault();
      this._setCurve(role, addPoint(curve, toMinute(p.x, this._width), toValue(p.y, HEIGHT, PAD)));
      this._render();
      this._preview(true);
    }
  }

  _onMove(e) {
    if (!this._drag) return;
    const p = this._local(e);
    if (!this._drag.moved && Math.hypot(p.x - this._drag.start.x, p.y - this._drag.start.y) < 4) return;
    this._drag.moved = true;
    clearTimeout(this._longPress);
    const role = this._selectedRole;
    const h = this._drag.handle;
    const minute = this._drag.axis === "y" ? h.minute : toMinute(p.x, this._width);
    const value = this._drag.axis === "x" ? h.value : toValue(p.y, HEIGHT, PAD);
    const before = this._program[role];
    const next = applyDrag(before, this._drag.id, minute, value);
    if (next.mode === "points") {
      // le point suit le doigt : si l'heure visée était libre, il porte maintenant ce nom
      const time = formatHM(snapMinute(minute));
      if (!(time in before.points)) this._drag.id = `p:${time}`;
    }
    this._setCurve(role, next);
    this._tip.style.display = "block";
    this._tip.textContent = `${formatHM(snapMinute(minute))} · ${snapValue(value)} %`;
    this._drawChart();
    this.shadowRoot.querySelector(".info").textContent = this._infoText();
    this._preview();
  }

  _onUp(e) {
    clearTimeout(this._longPress);
    if (!this._drag) return;
    this._svg.releasePointerCapture?.(e.pointerId);
    const moved = this._drag.moved;
    this._drag = null;
    this._tip.style.display = "none";
    if (moved) {
      this._render();
      this._preview(true);
    }
  }

  _onDouble(e) {
    const role = this._selectedRole;
    const curve = role && this._program[role];
    if (!curve || curve.mode !== "points") return;
    const handle = this._hit(this._local(e));
    if (!handle) return;
    this._setCurve(role, removePoint(curve, handle.id.slice(2)));
    this._render();
    this._preview(true);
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
if (!window.customCards.some((c) => c.type === "aquarium-light-card")) window.customCards.push({
  type: "aquarium-light-card",
  name: "Aquarium Light",
  description: "Courbes de l'aquarium sur 24 h, réglables par glissement / 24 h light curves, editable by dragging.",
  preview: false,
});
