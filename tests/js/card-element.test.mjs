import { test } from "node:test";
import assert from "node:assert/strict";

// Stubs minimaux du navigateur : pas de rendu DOM, on teste l'enregistrement et l'état.
const registry = new Map();
globalThis.HTMLElement = class {
  attachShadow() { this.shadowRoot = { innerHTML: "", querySelector: () => null, querySelectorAll: () => [] }; return this.shadowRoot; }
  dispatchEvent() { return true; }
};
globalThis.customElements = { define: (n, c) => registry.set(n, c), get: (n) => registry.get(n) };
globalThis.window = globalThis;
globalThis.ResizeObserver = class { observe() {} disconnect() {} };

await import("../../custom_components/aquarium_light/frontend/aquarium-light-card.js");

test("registers card and editor", () => {
  assert.ok(registry.has("aquarium-light-card") && registry.has("aquarium-light-card-editor"));
  assert.equal(globalThis.window.customCards[0].type, "aquarium-light-card");
});

test("refresh keeps draft", async () => {
  const card = new (registry.get("aquarium-light-card"))();
  card._render = () => {};
  card.setConfig({ type: "custom:aquarium-light-card", aquarium: "E1" });
  card._hass = { language: "fr", callWS: async () => ({ samples: { white: [[0, 1]] }, programs: {}, active_program: "Normal",
                                                         roles_in_use: ["white"], now_minute: 0 }) };
  await card.refresh();
  assert.deepEqual(card._samples, { white: [[0, 1]] });
  card._draft = { name: "Normal", program: {}, settings: {}, base: {} };
  card._samples = { white: [[0, 9]] };
  await card.refresh();
  assert.deepEqual(card._samples, { white: [[0, 9]] });
});

test("setConfig rejects non-object", () => {
  const card = new (registry.get("aquarium-light-card"))();
  assert.throws(() => card.setConfig(null));
});

test("preview error disables save state", async () => {
  const card = new (registry.get("aquarium-light-card"))();
  card._render = () => {};
  card.setConfig({ type: "custom:aquarium-light-card", aquarium: "E1" });
  card._hass = { language: "fr", callWS: async () => { const e = new Error("x"); e.code = "invalid_ramp"; throw e; } };
  card._draft = { name: "Normal", program: { white: {} }, settings: {}, base: {} };
  await card._preview(true);
  assert.equal(card._error, "invalid_ramp");
});

test("chart width follows the chart box and drawing is not letterboxed", () => {
  let observed = null;
  let callback = null;
  const saved = globalThis.ResizeObserver;
  globalThis.ResizeObserver = class { constructor(cb) { callback = cb; } observe(t) { observed = t; } disconnect() {} };
  const card = new (registry.get("aquarium-light-card"))();
  try {
    card._render = () => {};
    card._built = true;
    card._chart = { id: "chart" };
    card.connectedCallback();
    assert.equal(observed, card._chart);
    callback([{ contentRect: { width: 350 } }]);
    assert.equal(card._width, 350);
    const attrs = {};
    card._svg = { setAttribute: (k, v) => { attrs[k] = v; }, classList: { toggle() {} }, innerHTML: "" };
    card._drawChart();
    assert.equal(attrs.preserveAspectRatio, "none");
    assert.equal(attrs.viewBox, "0 0 350 210");
  } finally {
    card.disconnectedCallback();
    globalThis.ResizeObserver = saved;
  }
});

test("changing aquarium in config drops the draft and reloads", async () => {
  const card = new (registry.get("aquarium-light-card"))();
  card._render = () => {};
  const calls = [];
  card.setConfig({ type: "custom:aquarium-light-card", aquarium: "E1" });
  card._hass = { language: "fr", callWS: async (m) => { calls.push(m); return { samples: {}, programs: {}, active_program: "Normal", roles_in_use: [], now_minute: 0 }; } };
  card._draft = { name: "Normal", program: {}, settings: {}, base: {} };
  card._error = "invalid_ramp";
  card.setConfig({ type: "custom:aquarium-light-card", aquarium: "E2" });
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(card._draft, null);
  assert.equal(card._error, null);
  assert.equal(calls.at(-1).entry_id, "E2");
});

test("card-logic is loaded with the card's version", async () => {
  const mod = await import("../../custom_components/aquarium_light/frontend/aquarium-light-card.js?v=9.9.9");
  assert.match(mod.LOGIC_URL, /card-logic\.js\?v=9\.9\.9$/);
});

const STATE = () => ({
  entry_id: "E1", title: "Bac", active_program: "Normal", roles_in_use: ["white"], now_minute: 900, phase: "day",
  programs: { Normal: { white: { mode: "points", interpolation: "smooth", points: { "10:00": 0, "11:00": 80, "19:00": 80, "20:00": 0 } } } },
  samples: { white: [[0, 0]] }, lamps: [{ lamp_id: "L1", name: "Lampe", program: null }],
  max_intensity: 100, maintenance_level: 100, maintenance_duration: 60, level_now: 80, auto_enabled: true,
  maintenance: { active: false, until: null }, moon: { phase: "full_moon", illumination: 98 },
});

function makeCard({ admin = true } = {}) {
  const card = new (registry.get("aquarium-light-card"))();
  card._render = () => {};
  card.setConfig({ type: "custom:aquarium-light-card", aquarium: "E1" });
  const calls = [];
  card._hass = {
    language: "fr", user: { is_admin: admin },
    callWS: async (m) => { calls.push(m); return m.type === "aquarium_light/get" ? STATE() : { samples: { white: [[0, 5]] }, ok: true }; },
    callService: async (...a) => { calls.push({ service: a }); },
  };
  card._state = STATE();
  return { card, calls };
}

test("stepping a moment creates a draft and asks for a preview", async () => {
  const { card, calls } = makeCard();
  await card._act("step", { time: "11:00", field: "value", dir: 1 });
  assert.equal(card._draft.program.white.points["11:00"], 85);
  assert.equal(card._state.programs.Normal.white.points["11:00"], 80, "l'état reçu n'est pas modifié");
  assert.ok(card._dirty);
  const preview = calls.find((c) => c.type === "aquarium_light/preview");
  assert.equal(preview.program.white.points["11:00"], 85);
});

test("a time already taken is refused with a message", async () => {
  const { card } = makeCard();
  await card._act("time", { time: "11:00", value: "19:00" });
  assert.equal(card._notice, "duplicate_time");
  assert.equal(card._noticeParams.time, "19:00");
  assert.ok(!card._draft || "11:00" in card._draft.program.white.points);
});

test("save sends only what changed", async () => {
  const { card, calls } = makeCard();
  await card._act("power", { value: "40" });
  await card._act("save");
  const sent = calls.filter((c) => c.type === "aquarium_light/settings" || c.type === "aquarium_light/save");
  assert.deepEqual(sent, [{ type: "aquarium_light/settings", entry_id: "E1", max_intensity: 40 }]);
  assert.equal(card._draft, null);
});

test("save of a curve sends the active program", async () => {
  const { card, calls } = makeCard();
  await card._act("add");
  await card._act("save");
  const save = calls.find((c) => c.type === "aquarium_light/save");
  assert.equal(save.name, "Normal");
  assert.equal(Object.keys(save.program.white.points).length, 5);
});

test("cancel drops every change", async () => {
  const { card } = makeCard();
  await card._act("auto", { value: false });
  assert.ok(card._dirty);
  await card._act("cancel");
  assert.equal(card._draft, null);
  assert.ok(!card._dirty);
});

test("non-admin cannot change anything", async () => {
  const { card, calls } = makeCard({ admin: false });
  await card._act("step", { time: "11:00", field: "value", dir: 1 });
  await card._act("power", { value: "10" });
  assert.equal(card._draft, null);
  assert.equal(calls.length, 0);
});

test("moon switch adds and removes the moon curve", async () => {
  const { card } = makeCard();
  card._state.roles_in_use = ["white", "moon"];
  await card._act("moon", { value: true });
  assert.equal(card._draft.program.moon.mode, "night");
  await card._act("moon", { value: false });
  assert.equal("moon" in card._draft.program, false);
});

test("a message about another action never blocks Save", async () => {
  const { card, calls } = makeCard();
  await card._act("step", { time: "11:00", field: "value", dir: 1 });
  await card._act("program", { value: "Autre" });
  assert.equal(card._notice, "save_first");
  await card._act("time", { time: "11:00", value: "19:00" });
  await card._act("save");
  assert.ok(calls.some((c) => c.type === "aquarium_light/save"));
});

test("the draft is saved to the program it was made from", async () => {
  const { card, calls } = makeCard();
  await card._act("step", { time: "11:00", field: "value", dir: 1 });
  const other = STATE();
  other.programs.Autre = clone(other.programs.Normal);
  other.active_program = "Autre";
  card._state = other; // un rafraîchissement : le programme a changé ailleurs
  await card._act("save");
  const save = calls.find((c) => c.type === "aquarium_light/save");
  assert.equal(save.name, "Normal");
});

test("program form is not applied over unsaved changes", async () => {
  const { card, calls } = makeCard();
  await card._act("form", { form: "delete" });
  await card._act("step", { time: "11:00", field: "value", dir: 1 });
  await card._act("form-ok", {});
  assert.equal(calls.filter((c) => c.type === "aquarium_light/program_delete").length, 0);
  assert.equal(card._notice, "save_first");
});

test("save does not undo a setting changed elsewhere", async () => {
  const { card, calls } = makeCard();
  await card._act("step", { time: "11:00", field: "value", dir: 1 });
  card._state = { ...card._state, max_intensity: 30, auto_enabled: false };
  await card._act("save");
  assert.equal(calls.filter((c) => c.type === "aquarium_light/settings").length, 0);
});

test("unchanged sections are not rebuilt and typed values stay out of the html", () => {
  const { card } = makeCard();
  let writes = 0;
  const el = { set innerHTML(v) { writes += 1; }, hidden: false };
  card.shadowRoot.querySelector = () => el;
  card._section("moments", "<b>x</b>");
  card._section("moments", "<b>x</b>");
  assert.equal(writes, 1);
  const a = card._momentsHtml();
  card._draft = { name: "Normal", program: { white: { ...STATE().programs.Normal.white, points: { "10:00": 0, "11:00": 55, "19:00": 80, "20:00": 0 } } }, settings: {}, base: {} };
  assert.equal(card._momentsHtml(), a);
});

test("dots can be dragged up and down on a phone", () => {
  const { card } = makeCard();
  const classes = {};
  card._svg = { setAttribute() {}, classList: { toggle: (c, on) => { classes[c] = on; } }, innerHTML: "" };
  card._drawChart();
  assert.equal(classes.editing, true);
});

const clone = (o) => JSON.parse(JSON.stringify(o));
