/**
 * Fächer-Effekt für Dokumentblätter: Die Blätter liegen als Stapel an einem
 * Punkt, fächern sich wie Karten in der Hand auf und gleiten nacheinander an
 * ihren Platz im Raster.
 */
export const FAN_MS = 1050;
/** Mehr Blätter ergeben keinen lesbaren Fächer; der Rest blendet nur ein. */
export const FAN_LIMIT = 10;
const FAN_SPREAD_DEG = 54;
const FAN_STEP_DEG = 12;
const FAN_WIDTH = 150;
const FAN_STEP = 34;

/** Lage eines Blattes im Fächer; die Mitte steht gerade und am höchsten. */
export function fanPose(index, count) {
  const middle = (count - 1) / 2;
  const side = middle ? (index - middle) / middle : 0;
  const turn = side * Math.min(FAN_SPREAD_DEG, FAN_STEP_DEG * (count - 1)) / 2;
  const x = side * Math.min(FAN_WIDTH, FAN_STEP * (count - 1)) / 2;
  return { x, y: Math.abs(side) * Math.abs(turn) * 0.45, turn };
}

/** Wie weit das äußerste Blatt samt Drehung und Überschwingen über den Stapel ragt. */
export function fanReach(count, height) {
  const { x, turn } = fanPose(count - 1, count);
  return (x + height * Math.sin(turn * Math.PI / 180)) * 1.1;
}

/** dx/dy: Weg vom Rasterplatz des Blattes zum gemeinsamen Stapel. */
export function fanKeyframes(index, count, dx, dy) {
  const { x, y, turn } = fanPose(index, count);
  const fanned = `translate(${dx + x}px, ${dy + y}px) rotate(${turn}deg)`;
  const leave = 0.46 + (count > 1 ? index / (count - 1) : 0) * 0.16;
  return [
    { offset: 0, transform: `translate(${dx}px, ${dy + 14}px) rotate(0deg) scale(0.92)`, opacity: 0, easing: 'ease-out' },
    { offset: 0.1, transform: `translate(${dx}px, ${dy}px) rotate(0deg) scale(1)`, opacity: 1, easing: 'cubic-bezier(0.3, 1.5, 0.5, 1)' },
    { offset: 0.38, transform: fanned, opacity: 1 },
    { offset: leave, transform: fanned, opacity: 1, easing: 'cubic-bezier(0.3, 1.25, 0.45, 1)' },
    { offset: 1, transform: 'translate(0px, 0px) rotate(0deg)', opacity: 1 },
  ];
}

/**
 * Fächert `sheets` (bereits an ihrem Platz) von der Mitte des Elements `anchor`
 * aus auf. `labels` (Titel, Datum) erscheinen, sobald die Blätter landen.
 */
export function fanOut({ sheets, labels = [], anchor, bounds }) {
  const rects = sheets.map((sheet) => sheet.getBoundingClientRect());
  const area = bounds.getBoundingClientRect();
  const from = (anchor || sheets[0]).getBoundingClientRect();
  const half = rects[0].width / 2;
  const margin = Math.min(area.width / 2, half + fanReach(sheets.length, rects[0].height));
  const center = Math.min(area.right - margin, Math.max(area.left + margin, from.left + from.width / 2));
  const animations = sheets.map((sheet, index) => sheet.animate(
    fanKeyframes(index, sheets.length, center - half - rects[index].left, rects[0].top - rects[index].top),
    { id: 'doc-fan', duration: FAN_MS, fill: 'backwards' },
  ));
  labels.forEach((label) => animations.push(label.animate(
    [{ opacity: 0 }, { opacity: 1 }],
    { id: 'doc-fan-label', duration: 260, delay: FAN_MS * 0.72, fill: 'backwards', easing: 'ease-out' },
  )));
  return animations;
}
