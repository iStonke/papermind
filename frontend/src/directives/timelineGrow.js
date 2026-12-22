/**
 * Lässt eine senkrechte Zeitachse wachsen: Die Linie läuft nach unten, und jeder
 * Eintrag erscheint, sobald ihre Spitze ihn erreicht. Weiter unten liegende
 * Einträge folgen beim Scrollen. Jeder Eintrag bewegt sich nur einmal; ein neuer
 * `key` (Sortierung, Filter) lässt die Achse von vorn wachsen.
 *
 * Erwartet als direkte Kinder [data-grow-line] sowie die Einträge [data-grow].
 */
const states = new WeakMap();
// Quadratisches Ausklingen; reachedAt() ist die zugehörige Umkehrfunktion.
const EASE_OUT = 'cubic-bezier(.3333, .6667, .6667, 1)';
const reachedAt = progress => 1 - Math.sqrt(1 - Math.min(1, Math.max(0, progress)));

function disabled(el) {
  return Boolean(el.closest('.pm-no-animations')) || window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}
const itemsOf = el => [...el.querySelectorAll(':scope > [data-grow]')];
const lineOf = el => el.querySelector(':scope > [data-grow-line]');

function show(state, item) {
  state.waiting.delete(item);
  state.observer.unobserve(item);
  item.dataset.grow = 'shown';
}
function finish(el, state) {
  state.growth?.cancel();
  state.growth = null;
  lineOf(el).style.height = '';
  for (const item of itemsOf(el)) show(state, item);
}
function grow(el, state, entries) {
  if (disabled(el)) return finish(el, state);
  const reached = new Set(entries.filter(entry => entry.isIntersecting && state.waiting.has(entry.target)).map(entry => entry.target));
  if (!reached.size) return;
  const items = itemsOf(el);
  const last = items.findLastIndex(item => reached.has(item));
  const line = lineOf(el);
  const from = line.offsetHeight;
  const done = items.slice(last + 1).every(item => !state.waiting.has(item));
  // Fertig gewachsen folgt die Linie wieder von selbst der Höhe der Liste.
  if (done) line.style.height = '';
  const to = done ? el.clientHeight - line.offsetTop : items[last].offsetTop + items[last].offsetHeight;
  const distance = Math.max(0, to - from);
  const duration = distance ? Math.min(1100, Math.max(320, distance * 1.6)) : 0;
  if (distance) {
    state.growth?.cancel();
    if (!done) line.style.height = to + 'px';
    state.growth = line.animate([{ height: from + 'px' }, { height: to + 'px' }], { duration, easing: EASE_OUT });
  }
  items.slice(0, last + 1).forEach(item => {
    if (!state.waiting.has(item)) return;
    show(state, item);
    if (!reached.has(item)) return; // beim schnellen Scrollen übersprungen
    const delay = distance ? duration * reachedAt((item.offsetTop - from) / distance) : 0;
    const timing = { delay, easing: 'ease-out', fill: 'backwards' };
    item.animate([{ opacity: 0, transform: 'translateY(6px)' }, { opacity: 1, transform: 'none' }], { ...timing, duration: 420 });
    item.querySelector('[data-grow-node]')?.animate([{ transform: 'scale(.6)' }, { transform: 'none' }], { ...timing, duration: 480 });
  });
}
function watchNew(el, state) {
  if (disabled(el)) return finish(el, state);
  for (const item of itemsOf(el)) {
    if (item.dataset.grow || state.waiting.has(item)) continue;
    item.dataset.grow = 'waiting';
    state.waiting.add(item);
    state.observer.observe(item);
  }
}
function restart(el, state) {
  state.growth?.cancel();
  state.growth = null;
  state.observer.disconnect();
  state.waiting.clear();
  if (disabled(el)) return finish(el, state);
  lineOf(el).style.height = '0px';
  for (const item of itemsOf(el)) item.dataset.grow = '';
  watchNew(el, state);
}

export const vTimelineGrow = {
  mounted(el, { value }) {
    const state = { key: value, waiting: new Set(), growth: null };
    state.observer = new IntersectionObserver(entries => grow(el, state, entries));
    states.set(el, state);
    restart(el, state);
  },
  updated(el, { value }) {
    const state = states.get(el);
    if (Object.is(state.key, value)) return watchNew(el, state);
    state.key = value;
    restart(el, state);
  },
  unmounted(el) {
    const state = states.get(el);
    state.observer.disconnect();
    state.growth?.cancel();
    states.delete(el);
  },
};
