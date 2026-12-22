import { test } from "node:test";
import assert from "node:assert/strict";
import {
  parseHM, formatHM, snapMinute, snapValue, toX, toY, toMinute, toValue, roleColor,
  moments, setMoment, stepMoment, addMoment, removeMoment, dragMoment, newMoon, errorText,
} from "../../custom_components/aquarium_light/frontend/card-logic.js";

const curve = (points, interpolation = "smooth") => ({ mode: "points", points, interpolation });
const DAYCURVE = curve({ "10:00": 0, "11:00": 80, "19:00": 80, "20:00": 0 });

test("time helpers", () => {
  assert.equal(parseHM("17:30"), 1050);
  assert.equal(formatHM(1050), "17:30");
  assert.equal(formatHM(1440), "00:00");
  assert.equal(snapMinute(1052), 1050);
  assert.equal(snapValue(101), 100);
  assert.equal(snapValue(-3), 0);
  assert.equal(roleColor("white"), "#f2b632");
  assert.equal(roleColor("x"), "#888888");
});

test("coordinates round trip", () => {
  assert.equal(toX(720, 600), 300);
  assert.equal(toMinute(300, 600), 720);
  assert.equal(toY(100, 220, 16), 16);
  assert.equal(toY(0, 220, 16), 204);
  assert.equal(toValue(110, 220, 16), 50);
});

test("moments are sorted and numbered by time", () => {
  const m = moments(curve({ "20:00": 0, "10:00": 5 }));
  assert.deepEqual(m, [{ time: "10:00", minute: 600, value: 5 }, { time: "20:00", minute: 1200, value: 0 }]);
});

test("setMoment changes time and value, keeps order and interpolation", () => {
  const r = setMoment(DAYCURVE, "11:00", { time: "12:15", value: 70 });
  assert.equal(r.error, undefined);
  assert.deepEqual(Object.keys(r.curve.points), ["10:00", "12:15", "19:00", "20:00"]);
  assert.equal(r.curve.points["12:15"], 70);
  assert.equal(r.curve.interpolation, "smooth");
  assert.equal(DAYCURVE.points["11:00"], 80, "immuable");
});

test("setMoment refuses a time already taken", () => {
  const r = setMoment(DAYCURVE, "11:00", { time: "19:00" });
  assert.deepEqual(r, { error: "duplicate_time", time: "19:00" });
});

test("setMoment clamps value and rejects bad time", () => {
  assert.equal(setMoment(DAYCURVE, "11:00", { value: 140 }).curve.points["11:00"], 100);
  assert.equal(setMoment(DAYCURVE, "11:00", { time: "25:99" }).error, "invalid_time");
});

test("stepMoment moves by 5 min or 5 %, never past the day", () => {
  assert.equal(stepMoment(DAYCURVE, "11:00", "value", 1).curve.points["11:00"], 85);
  assert.ok("11:05" in stepMoment(DAYCURVE, "11:00", "time", 1).curve.points);
  assert.ok("09:55" in stepMoment(DAYCURVE, "10:00", "time", -1).curve.points);
  const late = curve({ "23:55": 0, "10:00": 5 });
  assert.ok("23:55" in stepMoment(late, "23:55", "time", 1).curve.points);
  assert.equal(stepMoment(DAYCURVE, "10:00", "value", -1).curve.points["10:00"], 0);
  assert.equal(stepMoment(DAYCURVE, "10:00", "time", 1).curve.points["10:05"], 0);
  assert.equal(stepMoment(curve({ "10:00": 0, "10:05": 9 }), "10:00", "time", 1).error, "duplicate_time");
});

test("addMoment fills the biggest gap with the value in between", () => {
  const r = addMoment(DAYCURVE);
  assert.equal(r.time, "15:00");
  assert.equal(r.curve.points["15:00"], 80);
  const one = addMoment(curve({ "12:00": 40 }));
  assert.equal(Object.keys(one.curve.points).length, 2);
  assert.equal(one.curve.points[one.time], 40);
});

test("removeMoment refuses the last one", () => {
  assert.deepEqual(Object.keys(removeMoment(DAYCURVE, "11:00").points), ["10:00", "19:00", "20:00"]);
  const single = curve({ "12:00": 40 });
  assert.equal(removeMoment(single, "12:00"), single);
});

test("dragMoment snaps, stays inside the day and follows the new time", () => {
  const r = dragMoment(DAYCURVE, "11:00", 1440, 61.4);
  assert.equal(r.time, "23:55");
  assert.equal(r.curve.points["23:55"], 61);
  const blocked = dragMoment(DAYCURVE, "11:00", 1140, 30);
  assert.equal(blocked.time, "11:00");
  assert.equal(blocked.curve.points["11:00"], 30);
});

test("newMoon is a night curve at 5 %", () => {
  assert.deepEqual(newMoon(), { mode: "night", level: 5, min_level: 0, follow_phase: true, ramp_min: 30 });
});

test("errors are plain words in both languages", () => {
  assert.equal(errorText("duplicate_time", "fr", { time: "17:00" }), "Il y a déjà un moment à 17:00.");
  assert.equal(errorText("unauthorized", "fr"), "Seul un administrateur peut modifier les réglages.");
  assert.equal(errorText("last_program", "en"), "The last program cannot be deleted.");
  assert.equal(errorText("strange", "fr"), "Erreur : strange");
});

test("addMoment after the chosen moment", () => {
  assert.equal(addMoment(DAYCURVE, "11:00").time, "15:00");
  const late = addMoment(DAYCURVE, "20:00");
  assert.equal(late.time, "21:00");
  assert.equal(late.curve.points["21:00"], 0);
  assert.equal(addMoment(curve({ "10:00": 0, "23:30": 5 }), "23:30").time, "23:55");
});

test("moments keep the midnight link", () => {
  const c = { ...DAYCURVE, wrap: "cyclic" };
  assert.equal(setMoment(c, "11:00", { value: 10 }).curve.wrap, "cyclic");
  assert.equal(addMoment(c).curve.wrap, "cyclic");
});
