import { nextTick } from 'vue';

import { motionOff } from './expandPanel.js';
import { loadingFigureVisible } from './loadingScreen.js';

const ACTIVE_CLASS = 'pm-auth-transition';
const FLIGHT = { duration: 600, easing: 'cubic-bezier(.4, 0, .1, 1)', fill: 'both' };
const SKIP_EVENTS = ['pointerdown', 'keydown'];
/** Was auf der einen Seite abhebt, landet auf seinem Gegenstück. */
const LOGIN = { mark: '.login__figure', name: '.login__name' };
const LOADING = { mark: '.app-loading__figure', name: '.app-loading__name' };
const APP = { mark: '.sidebar-brand__mark', name: '.sidebar-brand__name' };

const wait = (ms) => new Promise((resolve) => { window.setTimeout(resolve, ms); });

/** Wartet, bis die Zielfläche steht – höchstens `limit` ms (der Browser bricht nach 4 s ab). */
async function untilPresent(selector, limit = 1500) {
  const end = performance.now() + limit;
  while (!document.querySelector(selector) && performance.now() < end) await wait(16);
}

function visibleRect(selector) {
  const rect = document.querySelector(selector)?.getBoundingClientRect();
  return rect?.width && rect.height ? rect : null;
}

/**
 * Wechsel zwischen Anmeldung und App: Blatt und Schriftzug gleiten in die Marke
 * der Seitenleiste und beim Abmelden zurück (Styles: theme/authTransition.css).
 *
 * Benannt wird nur das ausgehende Element; sein Gegenstück bleibt verborgen und
 * löst es erst bei der Landung ab. WebKit zeichnet ankommende benannte Elemente nicht, ein
 * gewöhnlicher Morph ließe das Logo dort bis zum Schluss verschwinden.
 *
 * Ohne Browser-Unterstützung oder bei ausgeschalteten Animationen wird direkt
 * gewechselt.
 */
async function runAuthTransition(navigate, from, to) {
  if (!document.startViewTransition || motionOff()) return navigate();
  const root = document.documentElement;
  const parts = Object.keys(from);
  for (const part of parts) {
    const element = document.querySelector(from[part]);
    if (element) element.style.viewTransitionName = `pm-auth-${part}`;
  }
  root.classList.add(ACTIVE_CLASS);

  let navigation;
  const targets = {};
  const arrivals = [];
  const transition = document.startViewTransition(async () => {
    navigation = navigate();
    await navigation;
    await untilPresent(to.mark);
    await nextTick();
    for (const part of parts) {
      targets[part] = visibleRect(to[part]);
      if (!targets[part]) continue;
      const arrival = document.querySelector(to[part]).animate(
        [{ opacity: 0 }, { opacity: 0, offset: 0.88 }, { opacity: 1, offset: 0.93 }, { opacity: 1 }],
        { duration: FLIGHT.duration, fill: 'backwards' },
      );
      arrival.pause();
      arrivals.push(arrival);
    }
  });

  transition.ready.then(() => {
    arrivals.forEach((arrival) => arrival.play());
    for (const part of parts) {
      const rect = targets[part];
      // Ohne sichtbares Ziel (z. B. eingeklappte Leiste) blendet das Element nur aus.
      if (!rect) continue;
      root.animate(
        { width: `${rect.width}px`, height: `${rect.height}px`, transform: `translate(${rect.left}px, ${rect.top}px)` },
        { ...FLIGHT, pseudoElement: `::view-transition-group(pm-auth-${part})` },
      );
    }
  }).catch(() => { /* z. B. verdeckter Tab: gewechselt wird trotzdem */ });

  // Solange der Übergang läuft, nimmt die Seite keine Klicks an. Wer es eilig
  // hat, beendet ihn deshalb mit dem ersten Klick oder Tastendruck.
  const skip = () => transition.skipTransition();
  for (const type of SKIP_EVENTS) window.addEventListener(type, skip, true);
  transition.finished.catch(() => {}).finally(() => {
    for (const type of SKIP_EVENTS) window.removeEventListener(type, skip, true);
    arrivals.forEach((arrival) => arrival.cancel());
    root.classList.remove(ACTIVE_CLASS);
  });

  await transition.updateCallbackDone.catch(() => {});
  return navigation;
}

export const enterApp = (navigate) => runAuthTransition(navigate, LOGIN, APP);
/**
 * Ladescreen → App. Nach der Anmeldung läuft bereits deren Übergang, und kurze
 * Ladezeiten zeigen gar keine Figur; dann wird direkt gewechselt.
 */
export function revealApp(show) {
  const running = document.documentElement.classList.contains(ACTIVE_CLASS);
  if (running || !loadingFigureVisible()) return show();
  return runAuthTransition(show, LOADING, APP);
}
export const leaveApp = (navigate) => runAuthTransition(navigate, APP, LOGIN);
