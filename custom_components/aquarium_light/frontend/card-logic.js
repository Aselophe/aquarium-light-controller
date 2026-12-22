// Logique pure de la carte Aquarium Light : coordonnées et « moments de la journée ».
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
  const match = /^(\d{1,2}):(\d{2})$/.exec(String(text).trim());
  if (!match) return NaN;
  const h = Number(match[1]);
  const m = Number(match[2]);
  return h < 24 && m < 60 ? h * 60 + m : NaN;
}

export function formatHM(minute) {
  const m = ((Math.round(minute) % DAY) + DAY) % DAY;
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
export const snapMinute = (m) => clamp(Math.round(m / 5) * 5, 0, DAY);
export const snapValue = (v) => clamp(Math.round(v), 0, 100);
const LAST_MINUTE = DAY - 5; // 23:55 : un moment ne passe jamais au lendemain

// ------------------------------------------------------------- coordonnées
export const toX = (minute, width) => (minute / DAY) * width;
export const toMinute = (x, width) => (x / width) * DAY;
export const toY = (value, height, pad) => height - pad - (value / 100) * (height - 2 * pad);
export const toValue = (y, height, pad) => ((height - pad - y) / (height - 2 * pad)) * 100;

// --------------------------------------------------- moments de la journée
// Une courbe en points : { mode: "points", points: { "HH:MM": % }, interpolation }.
// Toutes les fonctions sont immuables et renvoient une nouvelle courbe.

function sorted(points) {
  return Object.fromEntries(Object.entries(points).sort(([a], [b]) => parseHM(a) - parseHM(b)));
}

export function moments(curve) {
  return Object.entries(curve.points)
    .map(([time, value]) => ({ time, minute: parseHM(time), value }))
    .sort((a, b) => a.minute - b.minute);
}

/** Change l'heure et/ou la valeur d'un moment. Renvoie { curve } ou { error, time }. */
export function setMoment(curve, oldTime, { time, value } = {}) {
  const minute = time === undefined ? parseHM(oldTime) : parseHM(time);
  if (Number.isNaN(minute)) return { error: "invalid_time", time };
  const target = formatHM(minute);
  if (target !== oldTime && target in curve.points) return { error: "duplicate_time", time: target };
  const points = { ...curve.points };
  const current = points[oldTime];
  delete points[oldTime];
  points[target] = value === undefined ? current : clamp(Math.round(Number(value) * 10) / 10, 0, 100);
  return { curve: { ...curve, points: sorted(points) }, time: target };
}

/** Boutons − / + : 5 minutes ou 5 %, sans sortir de la journée. */
export function stepMoment(curve, time, field, direction) {
  if (field === "value") {
    return setMoment(curve, time, { value: Math.round(curve.points[time] + 5 * direction) });
  }
  const minute = clamp(parseHM(time) + 5 * direction, 0, LAST_MINUTE);
  return setMoment(curve, time, { time: formatHM(minute) });
}

/**
 * Ajoute un moment : juste après le moment choisi (`after`), au milieu de l'écart
 * avec le suivant, ou une heure plus tard s'il est le dernier. Sans moment choisi :
 * au milieu du plus grand écart entre deux moments.
 */
export function addMoment(curve, after = null) {
  const list = moments(curve);
  const put = (minute, value) => {
    const time = formatHM(minute);
    if (time in curve.points) return null;
    return { curve: { ...curve, points: sorted({ ...curve.points, [time]: value }) }, time };
  };
  const index = list.findIndex((m) => m.time === after);
  if (index >= 0) {
    const current = list[index];
    const next = list[index + 1];
    const result = next
      ? put(snapMinute((current.minute + next.minute) / 2), Math.round((current.value + next.value) / 2))
      : put(Math.min(current.minute + 60, LAST_MINUTE), current.value);
    if (result) return result;
  }
  let best = null;
  const consider = (start, end, value) => {
    const minute = Math.min(snapMinute((start + end) / 2), LAST_MINUTE);
    if (end - start >= 10 && !(formatHM(minute) in curve.points) && (!best || end - start > best.gap)) {
      best = { gap: end - start, minute, value };
    }
  };
  if (list.length === 1) {
    consider(list[0].minute, DAY, list[0].value);
    consider(0, list[0].minute, list[0].value);
  }
  for (let i = 0; i + 1 < list.length; i++) {
    consider(list[i].minute, list[i + 1].minute, Math.round((list[i].value + list[i + 1].value) / 2));
  }
  return best ? put(best.minute, best.value) : { curve, time: null };
}

export function removeMoment(curve, time) {
  if (!(time in curve.points) || Object.keys(curve.points).length <= 1) return curve;
  const points = { ...curve.points };
  delete points[time];
  return { ...curve, points };
}

/** Glissement d'un rond : heure à 5 min (jamais après 23:55), valeur à 1 %. */
export function dragMoment(curve, time, minute, value) {
  const target = formatHM(clamp(snapMinute(minute), 0, LAST_MINUTE));
  const v = snapValue(value);
  if (target !== time && target in curve.points) {
    return { curve: { ...curve, points: { ...curve.points, [time]: v } }, time };
  }
  const points = { ...curve.points };
  delete points[time];
  points[target] = v;
  return { curve: { ...curve, points: sorted(points) }, time: target };
}

export const newMoon = () => ({ mode: "night", level: 5, min_level: 0, follow_phase: true, ramp_min: 30 });

// ------------------------------------------------------------------ erreurs
export const ERRORS = {
  fr: {
    duplicate_time: "Il y a déjà un moment à {time}.",
    invalid_time: "Heure invalide : écrivez-la comme 17:30.",
    invalid_intensity: "La puissance doit être entre 0 et 100 %.",
    empty_profile: "La courbe doit garder au moins un moment.",
    no_main_curve: "Le programme doit garder une courbe de jour.",
    invalid_ramp: "L'allumage et l'extinction sont trop proches.",
    invalid_siesta: "La pause de midi n'est pas valable.",
    invalid_name: "Ce nom est vide ou déjà utilisé.",
    unknown_program: "Ce programme n'existe plus : la carte a été mise à jour.",
    last_program: "Impossible de supprimer le dernier programme.",
    unknown_lamp: "Cette lampe n'existe plus.",
    not_loaded: "L'aquarium n'est pas disponible pour le moment.",
    unauthorized: "Seul un administrateur peut modifier les réglages.",
    invalid_mode: "Données de courbe inconnues.",
    invalid_structure: "Données invalides.",
    invalid_format: "Valeur invalide.",
    save_first: "Enregistrez ou annulez d'abord vos changements.",
    unknown: "Erreur : {code}",
  },
  en: {
    duplicate_time: "There is already a moment at {time}.",
    invalid_time: "Invalid time: write it like 17:30.",
    invalid_intensity: "Power must be between 0 and 100 %.",
    empty_profile: "The curve must keep at least one moment.",
    no_main_curve: "The program must keep a daytime curve.",
    invalid_ramp: "Switch-on and switch-off are too close.",
    invalid_siesta: "The midday break is not valid.",
    invalid_name: "This name is empty or already used.",
    unknown_program: "This program no longer exists: the card has been updated.",
    last_program: "The last program cannot be deleted.",
    unknown_lamp: "This lamp no longer exists.",
    not_loaded: "The aquarium is not available right now.",
    unauthorized: "Only an administrator can change the settings.",
    invalid_mode: "Unknown curve data.",
    invalid_structure: "Invalid data.",
    invalid_format: "Invalid value.",
    save_first: "Save or cancel your changes first.",
    unknown: "Error: {code}",
  },
};

export function errorText(code, lang, params = {}) {
  const l = String(lang || "en").split("-")[0];
  const table = ERRORS[l] || ERRORS.en;
  const text = table[code] || ERRORS.en[code] || table.unknown;
  return text.replace(/\{(\w+)\}/g, (_, key) => (key === "code" ? code : params[key] ?? ""));
}
