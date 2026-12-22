// Logique pure de la carte Aquarium Light : coordonnées, poignées, glissements.
// Aucun calcul de courbe ici : les courbes affichées viennent de l'intégration.

export const DAY = 1440;

export const ROLE_COLORS = {
  white: "#f2b632",
  blue: "#2f7dd1",
  actinic: "#6a4bd8",
  red: "#d9483b",
  green: "#3aa65b",
  uv: "#b04fd1",
  moon: "#8fa3c7",
};

export const roleColor = (role) => ROLE_COLORS[role] || "#888888";

// ------------------------------------------------------------------ heures
export function parseHM(text) {
  const [h, m] = String(text).split(":").map(Number);
  return h * 60 + m;
}

export function formatHM(minute) {
  const m = ((Math.round(minute) % DAY) + DAY) % DAY;
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
export const snapMinute = (m) => clamp(Math.round(m / 5) * 5, 0, DAY);
export const snapValue = (v) => clamp(Math.round(v), 0, 100);

// ------------------------------------------------------------- coordonnées
export const toX = (minute, width) => (minute / DAY) * width;
export const toMinute = (x, width) => (x / width) * DAY;
export const toY = (value, height, pad) => height - pad - (value / 100) * (height - 2 * pad);
export const toValue = (y, height, pad) => ((height - pad - y) / (height - 2 * pad)) * 100;

// ----------------------------------------------------------------- poignées
export function handlesFor(curve) {
  if (curve.mode === "simple") {
    const sunrise = parseHM(curve.sunrise);
    const sunset = parseHM(curve.sunset);
    const ramp = curve.ramp_min;
    const handles = [
      { id: "sunrise", minute: sunrise, value: 0, axis: "x" },
      { id: "rampUp", minute: (sunrise + ramp) % DAY, value: curve.peak, axis: "xy" },
      { id: "rampDown", minute: (sunset - ramp + DAY) % DAY, value: curve.peak, axis: "xy" },
      { id: "sunset", minute: sunset, value: 0, axis: "x" },
    ];
    if (curve.siesta) {
      const start = parseHM(curve.siesta.start);
      const end = parseHM(curve.siesta.end);
      const length = (end - start + DAY) % DAY;
      handles.push(
        { id: "siestaStart", minute: start, value: curve.peak, axis: "x" },
        { id: "siestaEnd", minute: end, value: curve.peak, axis: "x" },
        { id: "siestaLevel", minute: (start + length / 2) % DAY, value: curve.siesta.level, axis: "y" },
      );
    }
    return handles;
  }
  if (curve.mode === "points") {
    return Object.entries(curve.points).map(([t, v]) => ({ id: `p:${t}`, minute: parseHM(t), value: v, axis: "xy" }));
  }
  if (curve.mode === "night") {
    return [{ id: "level", minute: 0, value: curve.level, axis: "y" }];
  }
  return [];
}

function sortedPoints(points) {
  return Object.fromEntries(Object.entries(points).sort(([a], [b]) => parseHM(a) - parseHM(b)));
}

// --------------------------------------------------------------- glissement
// Écart a − b en minutes, ramené dans ]−12 h, +12 h] (gère le passage de minuit).
const signedDiff = (a, b) => ((a - b + DAY / 2 + DAY) % DAY) - DAY / 2;

export function applyDrag(curve, handleId, minute, value) {
  const m = snapMinute(minute);
  const v = snapValue(value);
  if (curve.mode === "simple") {
    const sunrise = parseHM(curve.sunrise);
    const sunset = parseHM(curve.sunset);
    switch (handleId) {
      case "sunrise":
        return { ...curve, sunrise: formatHM(m) };
      case "sunset":
        return { ...curve, sunset: formatHM(m) };
      case "rampUp":
        return { ...curve, ramp_min: Math.max(5, signedDiff(m, sunrise)), peak: Math.max(1, v) };
      case "rampDown":
        return { ...curve, ramp_min: Math.max(5, signedDiff(sunset, m)), peak: Math.max(1, v) };
      case "siestaStart":
        return { ...curve, siesta: { ...curve.siesta, start: formatHM(m) } };
      case "siestaEnd":
        return { ...curve, siesta: { ...curve.siesta, end: formatHM(m) } };
      case "siestaLevel":
        return { ...curve, siesta: { ...curve.siesta, level: clamp(v, 0, curve.peak - 1) } };
      default:
        return curve;
    }
  }
  if (curve.mode === "points" && handleId.startsWith("p:")) {
    const old = handleId.slice(2);
    const target = formatHM(m);
    const points = { ...curve.points };
    if (target !== old && target in points) {
      points[old] = v; // heure déjà prise : seule la valeur change
      return { ...curve, points };
    }
    delete points[old];
    points[target] = v;
    return { ...curve, points: sortedPoints(points) };
  }
  if (curve.mode === "night" && handleId === "level") {
    return { ...curve, level: v, min_level: Math.min(curve.min_level ?? 0, v) };
  }
  return curve;
}

export function addPoint(curve, minute, value) {
  if (curve.mode !== "points") return curve;
  const t = formatHM(snapMinute(minute));
  if (t in curve.points) return curve;
  return { ...curve, points: sortedPoints({ ...curve.points, [t]: snapValue(value) }) };
}

export function removePoint(curve, time) {
  if (curve.mode !== "points" || !(time in curve.points) || Object.keys(curve.points).length <= 1) return curve;
  const points = { ...curve.points };
  delete points[time];
  return { ...curve, points };
}

// ------------------------------------------------------------------ erreurs
export const ERRORS = {
  fr: {
    invalid_ramp: "Transitions impossibles : le lever doit précéder le coucher, et la journée doit durer au moins deux transitions.",
    invalid_siesta: "Sieste impossible : elle doit être dans la journée, durer au moins une transition et rester sous l'intensité max.",
    invalid_intensity: "Intensité invalide (0 à 100 %).",
    invalid_time: "Heure invalide.",
    duplicate_time: "Deux points ont la même heure.",
    empty_profile: "La courbe est vide.",
    no_main_curve: "Le programme doit garder une courbe de jour.",
    unknown_program: "Ce programme n'existe plus : rechargez la carte.",
    not_loaded: "Aquarium introuvable ou non chargé.",
    invalid_mode: "Type de courbe inconnu.",
    invalid_structure: "Données invalides.",
  },
  en: {
    invalid_ramp: "Impossible transitions: sunrise must come before sunset, and the day must last at least two transitions.",
    invalid_siesta: "Impossible siesta: it must fit in the day, last at least one transition and stay below max intensity.",
    invalid_intensity: "Invalid intensity (0 to 100 %).",
    invalid_time: "Invalid time.",
    duplicate_time: "Two points share the same time.",
    empty_profile: "The curve is empty.",
    no_main_curve: "The program must keep a day curve.",
    unknown_program: "This program no longer exists: reload the card.",
    not_loaded: "Aquarium not found or not loaded.",
    invalid_mode: "Unknown curve type.",
    invalid_structure: "Invalid data.",
  },
};

export function errorText(code, lang) {
  const l = String(lang || "en").split("-")[0];
  return (ERRORS[l] && ERRORS[l][code]) || ERRORS.en[code] || code;
}
