/**
 * Fenster aus dem auslösenden Button herauswachsen und beim Schließen wieder
 * dorthin zurückgleiten lassen. Der Button merkt sich kurz als Ursprung vor;
 * das nächste Fenster, das sich öffnet, holt ihn ab und behält ihn.
 */
import { motionOff } from './expandPanel.js';

export const GROW_MS = 380;
export const SHRINK_MS = 280;
const GROW_EASE = 'cubic-bezier(0.4, 0, 0.1, 1)';
const SHRINK_EASE = 'cubic-bezier(0.4, 0, 0.2, 1)';
// Danach gilt der Klick als folgenlos, damit kein fremdes Fenster ihn übernimmt.
const ORIGIN_TTL_MS = 1000;

let pending = null;
let origins = new WeakMap(); // Fensterfläche → Button
const running = new WeakMap(); // Fensterfläche → laufende Animationen

export function setGrowOrigin(el) {
  pending = el ? { el, at: performance.now() } : null;
}

function takeGrowOrigin() {
  const origin = pending;
  pending = null;
  return origin && performance.now() - origin.at <= ORIGIN_TTL_MS ? origin.el : null;
}

/** Offene Fenster schließen danach wie üblich, ohne Rückweg in den Button. */
export function forgetGrowOrigins() {
  origins = new WeakMap();
}

/** Transform, der `box` (Ursprung: Mitte) genau auf `origin` abbildet. */
export function growTransform(origin, box) {
  const x = origin.left + origin.width / 2 - (box.left + box.width / 2);
  const y = origin.top + origin.height / 2 - (box.top + box.height / 2);
  return `translate(${x}px, ${y}px) scale(${origin.width / box.width}, ${origin.height / box.height})`;
}

function visibleRect(el) {
  const rect = el?.isConnected ? el.getBoundingClientRect() : null;
  return rect?.width && rect.height ? rect : null;
}

/** Ruhelage messen, ohne die Startverschiebung der CSS-Transition. */
function restingBox(el) {
  const { transform, transition } = el.style;
  el.style.transition = 'none';
  el.style.transform = 'none';
  const box = el.getBoundingClientRect();
  el.style.transform = transform;
  el.style.transition = transition;
  return box;
}

function stop(surface) {
  running.get(surface)?.forEach((animation) => animation.cancel());
  running.delete(surface);
}

// Der Inhalt blendet getrennt von der Fläche, weil er nahe am Button verzerrt ist.
function play(surface, frames, contentFrames, options) {
  const content = surface.querySelector(':scope > .v-card') || surface;
  running.set(surface, [
    surface.animate(frames, options),
    ...[...content.children].map((child) => child.animate(contentFrames, { ...options, easing: 'linear' })),
  ]);
}

/** Transition-Hook @enter. Ohne vorgemerkten Button bleibt es bei der CSS-Transition. */
export function growFromOrigin(el, surface = el) {
  const button = takeGrowOrigin();
  if (!surface) return;
  resetGrow(el, surface);
  origins.delete(surface);
  const origin = visibleRect(button);
  if (!origin) return;
  origins.set(surface, button);
  if (motionOff()) return;
  const box = restingBox(surface);
  if (!box.width || !box.height) return;
  play(
    surface,
    [
      { transform: growTransform(origin, box), transformOrigin: 'center', opacity: 0.35 },
      { opacity: 1, offset: 0.25 },
      { transform: 'none', transformOrigin: 'center', opacity: 1 },
    ],
    [{ opacity: 0 }, { opacity: 0, offset: 0.3 }, { opacity: 1 }],
    { duration: GROW_MS, easing: GROW_EASE },
  );
}

/** Transition-Hook @leave: Gegenstück, sofern der Button noch zu sehen ist. */
export function shrinkToOrigin(el, surface = el) {
  if (!surface || motionOff()) return;
  const origin = visibleRect(origins.get(surface));
  if (!origin) return;
  // Mitten im Öffnen geschlossen: vom aktuellen Stand aus zurück.
  const from = getComputedStyle(surface).transform;
  stop(surface);
  const box = restingBox(surface);
  if (!box.width || !box.height) return;
  // Vue entfernt das Fenster, sobald dessen CSS-Transition endet.
  el.style.transitionDuration = `${SHRINK_MS}ms`;
  el.style.transitionTimingFunction = 'ease-in';
  play(
    surface,
    [
      { transform: from, transformOrigin: 'center', opacity: 1 },
      { opacity: 1, offset: 0.92 },
      { transform: growTransform(origin, box), transformOrigin: 'center', opacity: 0 },
    ],
    [{ opacity: 1 }, { opacity: 0, offset: 0.4 }, { opacity: 0 }],
    { duration: SHRINK_MS, easing: SHRINK_EASE, fill: 'forwards' },
  );
}

/** Transition-Hook @after-leave: Fenster für das nächste Öffnen zurücksetzen. */
export function resetGrow(el, surface = el) {
  el.style.transitionDuration = '';
  el.style.transitionTimingFunction = '';
  if (surface) stop(surface);
}
