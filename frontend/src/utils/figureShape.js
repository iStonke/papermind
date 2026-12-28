/**
 * Maße der Dokumentfigur (LoginFigure.vue). Groß und klein sind dieselbe
 * Zeichnung mit anderen Zahlen; beim Übergang zwischen Anmeldung und
 * Seitenleiste wird zwischen ihnen gerechnet (utils/authTransition.js).
 *
 * x/y verorten das Blatt im Kasten, alles Weitere zählt ab seiner linken
 * oberen Ecke. ex, hx, gx und mh sind Abstände von der Blatt- bzw. Augenmitte.
 */
export const FIGURE_LARGE = {
  x: 8.4, y: 4, w: 103.2, h: 138.6, r: 15.2, fold: 31,
  edge: 3.4, foldLine: 3.4,
  ex: 18.7, ey: 69.3, rx: 5.7, ry: 8.3,
  hx: 1.9, hy: -3.5, hr: 2.2, gx: -1.8, gy: 3.7, gr: 1,
  mh: 27, my: 99.5, mc: 10.4, mw: 4.9, line: 3.9,
  unit: 1, detail: 1, outline: 1,
};
/** Für die Seitenleiste gekürzt; Augen und Mund sind im Verhältnis kräftiger. */
export const FIGURE_SMALL = {
  x: 1.5, y: 0, w: 25, h: 28, r: 5.5, fold: 9,
  edge: 1.5, foldLine: 1.2,
  ex: 5, ey: 13.4, rx: 2.15, ry: 3.1,
  hx: 0.65, hy: -1.2, hr: 0.85, gx: -0.6, gy: 1.3, gr: 0.3,
  mh: 6, my: 20.6, mc: 4, mw: 2.2, line: 1.5,
  unit: 0.26, detail: 0, outline: 1,
};
export const LARGE_BOX = { width: 120, height: 150 };
export const SMALL_BOX = { width: 28, height: 28 };

const RATIOS = new Set(['detail', 'outline']);

/** Rechnet eine Figur in Bildschirmpunkte um: so, wie sie in `rect` zu sehen ist. */
export function placeShape(shape, box, rect) {
  const scale = rect.width / box.width;
  const placed = {};
  for (const [key, value] of Object.entries(shape)) placed[key] = RATIOS.has(key) ? value : value * scale;
  placed.x += rect.left;
  placed.y += rect.top;
  return placed;
}

export function mixShapes(from, to, amount) {
  const mixed = {};
  for (const key of Object.keys(from)) mixed[key] = from[key] + (to[key] - from[key]) * amount;
  // Textzeilen, Glanz und Schatten sind fort, bevor sie zu klein zum Erkennen werden.
  const [large, share] = from.detail > to.detail ? [from.detail, amount] : [to.detail, 1 - amount];
  if (from.detail !== to.detail) mixed.detail = large * Math.max(0, 1 - share / 0.75);
  return mixed;
}

const n = (value) => Math.round(value * 1000) / 1000;

/** Pfade zu einer Figur. */
export function drawShape(s) {
  const f = s.fold / 58;
  const middle = s.w / 2;
  return {
    middle,
    sheet: `M${n(s.r)} 0H${n(s.w - s.fold)}L${n(s.w)} ${n(s.fold)}V${n(s.h - s.r)}a${n(s.r)} ${n(s.r)} 0 0 1 ${n(-s.r)} ${n(s.r)}H${n(s.r)}a${n(s.r)} ${n(s.r)} 0 0 1 ${n(-s.r)} ${n(-s.r)}V${n(s.r)}a${n(s.r)} ${n(s.r)} 0 0 1 ${n(s.r)} ${n(-s.r)}z`,
    fold: `M${n(s.w - s.fold)} 0q${n(3 * f)} ${n(22 * f)} 0 ${n(39 * f)}q${n(-f)} ${n(20 * f)} ${n(19 * f)} ${n(19 * f)}q${n(18 * f)} ${n(-2 * f)} ${n(39 * f)} 0`,
    mouth: `M${n(middle - s.mh)} ${n(s.my)}q${n(s.mh)} ${n(s.mc)} ${n(s.mh * 2)} 0`,
  };
}
