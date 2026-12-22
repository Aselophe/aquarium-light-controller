import { test } from "node:test";
import assert from "node:assert/strict";
import {
  parseHM, formatHM, snapMinute, snapValue, toX, toMinute, toY, toValue,
  handlesFor, applyDrag, addPoint, removePoint, roleColor, errorText,
} from "../../custom_components/aquarium_light/frontend/card-logic.js";

const S = { mode: "simple", sunrise: "10:00", sunset: "20:00", ramp_min: 60, peak: 80, siesta: null };

test("time helpers", () => {
  assert.equal(parseHM("10:30"), 630);
  assert.equal(formatHM(1445), "00:05");
  assert.equal(snapMinute(1447), 1440);
  assert.equal(snapMinute(-3), 0);
  assert.equal(snapValue(100.6), 100);
});

test("handles simple", () => {
  assert.deepEqual(handlesFor(S).map((h) => [h.id, h.minute, h.value, h.axis]), [
    ["sunrise", 600, 0, "x"], ["rampUp", 660, 80, "xy"], ["rampDown", 1140, 80, "xy"], ["sunset", 1200, 0, "x"]]);
});

test("handles siesta, points, night", () => {
  const sz = { ...S, siesta: { start: "13:00", end: "15:00", level: 20 } };
  assert.deepEqual(handlesFor(sz).slice(4).map((h) => [h.id, h.minute, h.value, h.axis]), [
    ["siestaStart", 780, 80, "x"], ["siestaEnd", 900, 80, "x"], ["siestaLevel", 840, 20, "y"]]);
  const P = { mode: "points", points: { "10:00": 0, "12:00": 50 }, interpolation: "linear" };
  assert.deepEqual(handlesFor(P).map((h) => h.id), ["p:10:00", "p:12:00"]);
  assert.deepEqual(handlesFor({ mode: "night", level: 3 }).map((h) => [h.id, h.value, h.axis]), [["level", 3, "y"]]);
});

test("drag rampUp changes ramp and peak, snapped", () => {
  assert.deepEqual(applyDrag(S, "rampUp", 693, 61.4), { ...S, ramp_min: 95, peak: 61 });
  assert.equal(S.ramp_min, 60);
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
  assert.equal(applyDrag(sz, "siestaStart", 811, 0).siesta.start, "13:30");
  assert.equal(sz.siesta.start, "13:00");
});

test("points add, move, remove", () => {
  const P = { mode: "points", points: { "10:00": 0, "12:00": 50 }, interpolation: "linear" };
  assert.deepEqual(Object.keys(addPoint(P, 662, 30).points), ["10:00", "11:00", "12:00"]);
  assert.equal(addPoint(P, 600, 30), P);
  assert.deepEqual(applyDrag(P, "p:12:00", 781, 40.6).points, { "10:00": 0, "13:00": 41 });
  assert.deepEqual(applyDrag(P, "p:12:00", 600, 40).points, { "10:00": 0, "12:00": 40 });
  assert.deepEqual(removePoint(P, "10:00").points, { "12:00": 50 });
});

test("remove last point refused", () => {
  const one = { mode: "points", points: { "10:00": 5 }, interpolation: "linear" };
  assert.equal(removePoint(one, "10:00"), one);
});

test("night level and coordinates", () => {
  const N = { mode: "night", level: 3, min_level: 2, follow_phase: true, ramp_min: 30 };
  assert.deepEqual(applyDrag(N, "level", 0, 1.2), { ...N, level: 1, min_level: 1 });
  assert.equal(toX(720, 1000), 500);
  assert.equal(toMinute(250, 1000), 360);
  assert.equal(toY(100, 300, 20), 20);
  assert.equal(toY(0, 300, 20), 280);
  assert.equal(toValue(150, 300, 20), 50);
  assert.ok(errorText("invalid_ramp", "fr").length > 0);
  assert.equal(errorText("zzz", "fr"), "zzz");
  assert.equal(roleColor("white"), "#f2b632");
  assert.equal(roleColor("violet"), "#888888");
});
