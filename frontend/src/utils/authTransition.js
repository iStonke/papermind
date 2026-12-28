import { nextTick } from 'vue';

import { motionOff } from './expandPanel.js';
import { createFlight } from './figureFlight.js';
import { loadingFigureVisible } from './loadingScreen.js';

const ACTIVE_CLASS = 'pm-auth-transition';
const SKIP_EVENTS = ['pointerdown', 'keydown'];
/** Was auf der einen Seite abhebt, landet auf seinem Gegenstück. */
const LOGIN = { mark: '.login__figure', name: '.login__name' };
const LOADING = { mark: '.app-loading__figure', name: '.app-loading__name' };
const APP = { mark: '.sidebar-brand__mark', name: '.sidebar-brand__name' };

/** Bricht den laufenden Übergang ab: alles steht sofort an seinem Platz. */
let endActive = null;
let leaving = false;

const wait = (ms) => new Promise((resolve) => { window.setTimeout(resolve, ms); });

/** Wartet, bis die Zielfläche steht – höchstens `limit` ms. */
async function untilPresent(selector, limit = 1500) {
  const end = performance.now() + limit;
  while (!document.querySelector(selector) && performance.now() < end) await wait(16);
}

/** !important: style.css hält #app sonst auf voller Deckkraft. */
function fade(elements, opacity) {
  for (const element of elements) {
    if (opacity === null) element.style.removeProperty('opacity');
    else element.style.setProperty('opacity', String(opacity), 'important');
  }
}

/**
 * Wechsel zwischen Anmeldung und App: Die alte Seite blendet aus, das Blatt
 * bleibt stehen. Dann fliegt es in die Seitenleiste (beim Abmelden zurück),
 * während die neue Seite einblendet. Den Flug zeichnet utils/figureFlight.js.
 *
 * Gewechselt wird, während nichts in Bewegung ist; der Aufbau der App lässt den
 * Flug deshalb nicht stocken. Bewusst ohne View Transitions: Sie können nur
 * strecken, nicht umformen, und WebKit zeichnet ankommende Elemente nicht.
 */
async function runAuthTransition(navigate, from, to) {
  endActive?.();
  if (document.hidden || motionOff()) return navigate();
  const root = document.documentElement;
  const page = document.getElementById('app');
  const surface = document.querySelector('.papermind-app');
  const old = [page, ...document.querySelectorAll('.v-overlay-container')].filter(Boolean);
  const flight = createFlight(from, { home: to === LOGIN });

  if (surface) root.style.setProperty('--pm-auth-surface', getComputedStyle(surface).getPropertyValue('--pm-app-surface'));
  root.classList.add(ACTIVE_CLASS);
  const end = () => {
    if (endActive !== end) return;
    endActive = null;
    // Wer es eilig hat, beendet den Übergang mit dem ersten Klick oder Tastendruck.
    for (const type of SKIP_EVENTS) window.removeEventListener(type, end, true);
    flight.land();
    fade(old, null);
    root.style.removeProperty('--pm-auth-surface');
    root.classList.remove(ACTIVE_CLASS);
  };
  endActive = end;
  leaving = to === LOGIN;
  for (const type of SKIP_EVENTS) window.addEventListener(type, end, true);

  await flight.rest((progress) => fade(old, 1 - progress));
  let result;
  try {
    result = await navigate();
    await untilPresent(to.mark);
    await nextTick();
  } catch (error) {
    end();
    throw error;
  } finally {
    leaving = false;
  }
  if (endActive !== end) return result;
  fade(old.slice(1), null);
  void flight.fly(to, (progress) => fade([page], progress)).then(end);
  return result;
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
/** App → Anmeldung. Läuft der Abschied schon (Abmelden im Kontomenü), wird nur gewechselt. */
export function leaveApp(navigate) {
  return leaving ? navigate() : runAuthTransition(navigate, APP, LOGIN);
}
