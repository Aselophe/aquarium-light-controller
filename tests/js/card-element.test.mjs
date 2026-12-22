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
  card._draft = { name: "Normal", program: {} };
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
  card._draft = { name: "Normal", program: { white: {} } };
  await card._preview(true);
  assert.equal(card._error, "invalid_ramp");
});
