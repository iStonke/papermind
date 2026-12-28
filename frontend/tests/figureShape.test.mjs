import assert from 'node:assert/strict';
import test from 'node:test';

import { drawShape, FIGURE_LARGE, FIGURE_SMALL, LARGE_BOX, mixShapes, placeShape, SMALL_BOX } from '../src/utils/figureShape.js';

test('both sizes know the same measures and fit their box', () => {
  assert.deepEqual(Object.keys(FIGURE_LARGE).sort(), Object.keys(FIGURE_SMALL).sort());
  for (const [shape, box] of [[FIGURE_LARGE, LARGE_BOX], [FIGURE_SMALL, SMALL_BOX]]) {
    assert.ok(shape.x >= 0 && shape.x + shape.w <= box.width);
    assert.ok(shape.y >= 0 && shape.y + shape.h <= box.height);
  }
});

test('placing scales lengths but not ratios', () => {
  const placed = placeShape(FIGURE_SMALL, SMALL_BOX, { left: 100, top: 50, width: 56, height: 56 });
  assert.equal(placed.x, 103);
  assert.equal(placed.y, 50);
  assert.equal(placed.w, 50);
  assert.equal(placed.outline, 1);
});

test('the flight starts and ends exactly on both figures, in either direction', () => {
  for (const [from, to] of [[FIGURE_LARGE, FIGURE_SMALL], [FIGURE_SMALL, FIGURE_LARGE]]) {
    assert.deepEqual(drawShape(mixShapes(from, to, 0)), drawShape(from));
    assert.deepEqual(drawShape(mixShapes(from, to, 1)), drawShape(to));
    assert.equal(mixShapes(from, to, 0).detail, from.detail);
    assert.equal(mixShapes(from, to, 1).detail, to.detail);
  }
  assert.equal(mixShapes(FIGURE_LARGE, FIGURE_SMALL, 0.8).detail, 0);
});
