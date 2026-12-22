/**
 * Weicher Wechsel zwischen zwei Filterständen einer Kartenliste:
 * verbleibende Einträge gleiten an ihren neuen Platz, neue blenden ein,
 * herausgefilterte blenden aus. `capture()` vor, `play()` nach dem DOM-Update.
 */
// Nur ein Hauch Überschwingen.
const GLIDE = 'cubic-bezier(.3, 1.12, .5, 1)';
const STEP = 16;
const MAX_STEPS = 8;

function motionDisabled(el) {
  return Boolean(el.closest('.pm-no-animations')) || matchMedia('(prefers-reduced-motion: reduce)').matches;
}
const wait = index => Math.min(index, MAX_STEPS) * STEP;

export function createFilterShuffle({ selector, keyOf }) {
  let animations = [];
  let layer = null;

  function stop() {
    animations.forEach(animation => animation.cancel());
    animations = [];
    layer?.remove();
    layer = null;
  }
  function run(el, keyframes, options) {
    const animation = el.animate(keyframes, options);
    animations.push(animation);
    return animation;
  }

  /** Sichtbare Einträge samt aktueller (auch gerade animierter) Lage merken. */
  function capture(root) {
    if (!root || motionDisabled(root)) { stop(); return null; }
    const view = root.getBoundingClientRect();
    const before = new Map();
    for (const el of root.querySelectorAll(selector)) {
      const rect = el.getBoundingClientRect();
      if (rect.bottom <= view.top || rect.top >= view.bottom) continue;
      before.set(keyOf(el), {
        el, x: rect.left + rect.width / 2, y: rect.top + rect.height / 2,
        width: el.offsetWidth, height: el.offsetHeight, opacity: getComputedStyle(el).opacity,
        listClass: el.parentElement.className,
      });
    }
    stop();
    return before;
  }

  function play(root, before) {
    if (!root?.isConnected || !before) return;
    const view = root.getBoundingClientRect();
    // Erst alles messen, dann animieren: sonst wird je Eintrag neu gelayoutet.
    const rows = [...root.querySelectorAll(selector)].map(el => ({ el, key: keyOf(el), rect: el.getBoundingClientRect() }));
    const keys = new Set(rows.map(row => row.key));
    const leaving = [...before].filter(([key]) => !keys.has(key)).map(([, old]) => old);

    let entering = 0;
    let moving = 0;
    for (const { el, key, rect } of rows) {
      const old = before.get(key);
      if (old) {
        const dx = old.x - (rect.left + rect.width / 2);
        const dy = old.y - (rect.top + rect.height / 2);
        if (Math.abs(dx) < 1 && Math.abs(dy) < 1) continue;
        run(el, [
          { transform: `translate(${dx}px, ${dy}px)`, opacity: old.opacity, zIndex: 2 },
          { transform: 'none', opacity: 1, zIndex: 2 },
        ], { duration: 380, delay: wait(moving++), easing: GLIDE, fill: 'backwards' });
      } else if (rect.bottom > view.top && rect.top < view.bottom) {
        const delay = 60 + wait(entering++);
        run(el, [{ transform: 'translateY(6px) scale(.96)' }, { transform: 'none' }],
          { duration: 300, delay, easing: GLIDE, fill: 'backwards' });
        run(el, [{ opacity: 0 }, { opacity: 1 }], { duration: 200, delay, easing: 'ease-out', fill: 'backwards' });
      }
    }
    if (leaving.length) dropOut(root, view, leaving);

    const current = animations;
    void Promise.allSettled(current.map(animation => animation.finished)).then(() => {
      if (animations === current) stop();
    });
  }

  /** Herausgefilterte Einträge als unbedienbare Kopien über der Liste ausblenden. */
  function dropOut(root, view, leaving) {
    layer = document.createElement('div');
    layer.className = 'filter-shuffle-layer';
    layer.setAttribute('aria-hidden', 'true');
    layer.inert = true;
    Object.assign(layer.style, {
      position: 'absolute', top: `${root.scrollTop}px`, left: 0, zIndex: 1,
      width: `${root.clientWidth}px`, height: `${root.clientHeight}px`, overflow: 'hidden', pointerEvents: 'none',
    });
    const ghosts = leaving.map(old => {
      const list = document.createElement('div');
      list.className = old.listClass;
      list.style.display = 'block';
      // Scoped CSS der Liste greift nur mit deren data-v-Attribut.
      for (const name of root.getAttributeNames()) if (name.startsWith('data-v-')) list.setAttribute(name, '');
      const ghost = old.el.cloneNode(true);
      for (const node of [ghost, ...ghost.querySelectorAll('[id], [data-file-id]')]) {
        node.removeAttribute('id');
        node.removeAttribute('data-file-id');
      }
      Object.assign(ghost.style, {
        position: 'absolute', margin: 0, width: `${old.width}px`, height: `${old.height}px`,
        left: `${old.x - old.width / 2 - view.left}px`, top: `${old.y - old.height / 2 - view.top}px`,
      });
      list.append(ghost);
      layer.append(list);
      return ghost;
    });
    root.append(layer);
    ghosts.forEach((ghost, index) => {
      run(ghost, [
        { transform: 'none', opacity: leaving[index].opacity },
        { transform: 'scale(.96)', opacity: 0 },
      ], { duration: 200, easing: 'ease-out', fill: 'both' });
    });
  }

  return { capture, play, stop };
}
