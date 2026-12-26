/** Kurze Ladezeiten zeigen nur die ruhige Fläche, kein aufblitzendes Gesicht. */
export const APPEAR_DELAY = 200;
/** So dicht aufeinander gehören zwei Instanzen zum selben Ladevorgang. */
const SAME_LOAD = 500;

let since = 0;
let visible = false;
let hiddenAt = -Infinity;

/** Meldet den Ladescreen an und liefert, wie lange dieser Ladevorgang schon zu sehen ist (ms). */
export function loadingScreenShown(now = performance.now()) {
  if (!visible && now - hiddenAt > SAME_LOAD) since = now;
  visible = true;
  return now - since;
}

export function loadingScreenHidden() {
  visible = false;
  hiddenAt = performance.now();
}

/** Steht die Figur schon da, sodass sie in die App gleiten kann? */
export function loadingFigureVisible(now = performance.now()) {
  return visible && now - since > APPEAR_DELAY + 150;
}
