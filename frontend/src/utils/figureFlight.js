import { h, render } from 'vue';

import { useDevSettings } from '../composables/useDevSettings.js';
import LoginFigure from '../components/LoginFigure.vue';
import { FIGURE_LARGE, FIGURE_SMALL, LARGE_BOX, mixShapes, placeShape, SMALL_BOX } from './figureShape.js';

const REST_MS = 200;
const FLIGHT_MS = 700;
/** Längste Zeit je Bild: Rechnet die neue Seite noch, wartet das Blatt, statt zu springen. */
const MAX_STEP = 34;
/** Zeitlupe, nur im DEV einschaltbar (Checkbox auf dem Anmeldebildschirm). */
const SLOWDOWN = 5;
const { preferences } = useDevSettings();
const WAITING_CLASS = 'pm-auth-waiting';

const clamp = (value) => Math.max(0, Math.min(1, value));
const ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);

function visible(selector) {
  const element = document.querySelector(selector);
  const rect = element?.getBoundingClientRect();
  return rect?.width && rect.height ? { element, rect } : null;
}

function shiftOf(element) {
  if (!element) return { x: 0, y: 0 };
  const { e, f } = new DOMMatrix(getComputedStyle(element).transform);
  return { x: e, y: f };
}

/** Stellung der Figur an einem Ende des Flugs: Maße, Blick, Farben. */
function readFigure(selector) {
  const svg = visible(`${selector} .figure`);
  if (!svg) return null;
  const small = svg.rect.width < 60;
  const shape = placeShape(small ? FIGURE_SMALL : FIGURE_LARGE, small ? SMALL_BOX : LARGE_BOX, svg.rect);
  shape.outline = Number(getComputedStyle(svg.element.querySelector('.figure__edge--sheet')).strokeOpacity);
  const look = shiftOf(svg.element.querySelector('.figure__look'));
  const read = shiftOf(svg.element.querySelector('.figure__read'));
  const mood = [...svg.element.classList].find((name) => name.startsWith('is-'))?.slice(3) || 'open';
  const written = 1 - parseFloat(getComputedStyle(svg.element.querySelector('.figure__mouth--text')).strokeDashoffset) / 100;
  return { shape, look: { x: look.x + read.x, y: look.y + read.y }, mood, written };
}

function readName(selector) {
  const name = visible(selector);
  if (!name) return null;
  const style = getComputedStyle(name.element);
  const accent = getComputedStyle(name.element.firstElementChild || name.element);
  return {
    rect: name.rect,
    html: name.element.innerHTML,
    color: style.color,
    accent: accent.color,
    css: { fontFamily: style.fontFamily, fontSize: style.fontSize, fontWeight: style.fontWeight, letterSpacing: style.letterSpacing },
  };
}

/** Uhr nach Bildern: `draw` bekommt den Fortschritt 0–1. Löst auf, wenn fertig oder abgebrochen. */
function play(ms, draw) {
  const duration = preferences.value.slowTransitions ? ms * SLOWDOWN : ms;
  let frame = 0;
  let elapsed = 0;
  let last = performance.now();
  let finish;
  const finished = new Promise((resolve) => { finish = resolve; });
  function step(now) {
    elapsed += Math.max(0, Math.min(now - last, MAX_STEP));
    last = now;
    draw(clamp(elapsed / duration));
    if (elapsed < duration) frame = requestAnimationFrame(step);
    else finish();
  }
  frame = requestAnimationFrame(step);
  return { finished, stop() { cancelAnimationFrame(frame); finish(); } };
}

const TOKENS = ['paper-top', 'paper', 'paper-low', 'fold', 'fold-edge', 'glow', 'shadow', 'ink', 'rule', 'text'];

/**
 * Blatt und Schriftzug lösen sich von der alten Seite, bleiben stehen, während
 * diese ausblendet, und gleiten dann zu ihren Gegenstücken auf der neuen.
 *
 * Das Blatt wird unterwegs neu gezeichnet statt gestreckt, denn groß und klein
 * haben verschiedene Proportionen. Fehlt ein Ziel (eingeklappte Leiste), blendet
 * es aus. `home`: Der Flug führt zurück zur Anmeldung.
 */
export function createFlight({ mark, name }, { home = false } = {}) {
  const from = { figure: readFigure(mark), name: readName(name) };
  let to = { figure: null, name: null };
  let current = null;
  let landed = false;
  const waiting = [];

  const layer = document.createElement('div');
  layer.className = 'pm-auth-flight';
  layer.setAttribute('aria-hidden', 'true');
  const themed = document.querySelector('.papermind-app');
  if (themed) {
    const tokens = getComputedStyle(themed);
    for (const token of TOKENS) layer.style.setProperty(`--pm-figure-${token}`, tokens.getPropertyValue(`--pm-figure-${token}`));
  }
  const sheet = document.createElement('div');
  layer.append(sheet);
  let title = null;
  if (from.name) {
    title = document.createElement('span');
    title.className = 'pm-auth-flight__name';
    title.innerHTML = from.name.html;
    Object.assign(title.style, from.name.css);
    layer.append(title);
  }

  function hide(...selectors) {
    for (const element of selectors.map((selector) => document.querySelector(selector)).filter(Boolean)) {
      element.classList.add(WAITING_CLASS);
      waiting.push(element);
    }
  }

  function draw(t) {
    // Deckkraft ohne Ziel: ausblenden.
    const leaving = clamp(1 - t / 0.35);
    if (from.figure) {
      const start = from.figure;
      const end = to.figure;
      const e = ease(t);
      const mix = (a, b) => a + (b - a) * e;
      sheet.style.opacity = end ? 1 : leaving;
      render(h(LoginFigure, {
        shape: end ? mixShapes(start.shape, end.shape, e) : start.shape,
        // Mit dem Abheben gleitet die Miene in die der Zielfigur.
        mood: t > 0 ? end?.mood ?? 'open' : start.mood === 'reading' ? 'open' : start.mood,
        progress: t > 0 ? end?.written ?? 1 : start.written,
        lookX: mix(start.look.x / start.shape.unit, end ? end.look.x / end.shape.unit : 0),
        lookY: mix(start.look.y / start.shape.unit, end ? end.look.y / end.shape.unit : 0),
      }), sheet);
    }
    if (title) {
      const start = from.name;
      const end = to.name ?? start;
      // In die Leiste folgt der Schriftzug dem Blatt, zurück eilt er ihm voraus:
      // derselbe Weg rückwärts, auf dem sich beide nie überdecken.
      const g = home ? 1 - ease(clamp((1 - t - 0.08) / 0.92)) : ease(clamp((t - 0.08) / 0.92));
      const mix = (a, b) => a + (b - a) * g;
      const shade = Math.round(clamp((t - 0.35) / 0.4) * 100);
      title.style.transform = `translate(${mix(start.rect.left, end.rect.left)}px, ${mix(start.rect.top, end.rect.top)}px) `
        + `scale(${mix(1, end.rect.width / start.rect.width)}, ${mix(1, end.rect.height / start.rect.height)})`;
      title.style.color = `color-mix(in srgb, ${start.color}, ${end.color} ${shade}%)`;
      if (title.firstElementChild) title.firstElementChild.style.color = `color-mix(in srgb, ${start.accent}, ${end.accent} ${shade}%)`;
      title.style.opacity = to.name ? 1 : leaving;
    }
  }

  draw(0);
  document.body.append(layer);
  hide(mark, name);

  return {
    /** Die alte Seite blendet aus, das Blatt bleibt stehen. */
    async rest(onProgress) {
      if (landed) return;
      current = play(REST_MS, onProgress);
      await current.finished;
    },
    /** Zu den Gegenstücken auf der neuen Seite, die dabei einblendet. */
    async fly(target, onProgress) {
      if (landed) return;
      to = { figure: readFigure(target.mark), name: readName(target.name) };
      // Was nicht mitfliegt (Schriftzug bei eingeklappter Leiste), blendet mit der Seite ein.
      if (from.figure) hide(target.mark);
      if (title) hide(target.name);
      current = play(FLIGHT_MS, (t) => { draw(t); onProgress(clamp((t - 0.15) / 0.55)); });
      await current.finished;
    },
    land() {
      if (landed) return;
      landed = true;
      current?.stop();
      render(null, sheet);
      layer.remove();
      waiting.forEach((element) => element.classList.remove(WAITING_CLASS));
    },
  };
}
