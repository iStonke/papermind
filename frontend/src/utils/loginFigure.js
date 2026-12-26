/** Blickrichtung (viewBox-Einheiten): vom Blatt aus zu einem Punkt auf dem Bildschirm. */
export function lookTowards(rect, x, y) {
  const dx = x - (rect.left + rect.width / 2);
  const dy = y - (rect.top + rect.height / 2);
  const distance = Math.hypot(dx, dy) || 1;
  const strength = Math.min(distance / 260, 1);
  // + 0 macht aus -0 eine 0.
  return { x: Math.round((dx / distance) * strength * 7) + 0, y: Math.round((dy / distance) * strength * 6) + 0 };
}

/** Blick ins Feld: links am Zeilenanfang, rechts am Feldende. */
export function lookAtText(textWidth, fieldWidth) {
  const progress = Math.min(Math.max(textWidth, 0) / Math.max(fieldWidth, 1), 1);
  return { x: Math.round((progress * 14 - 7) * 2) / 2, y: 6 };
}

/** Genau ein Gesichtsausdruck je Zustand; der wichtigste gewinnt. */
export function figureMood({ done, busy, error, matching, secret, revealed }) {
  if (done) return 'happy';
  if (busy) return 'reading';
  if (error) return 'puzzled';
  if (matching) return 'pleased';
  if (secret) return revealed ? 'peeking' : 'closed';
  return 'open';
}
