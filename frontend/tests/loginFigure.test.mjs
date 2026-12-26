import assert from 'node:assert/strict';
import test from 'node:test';

import { figureMood, lookAtText, lookTowards } from '../src/utils/loginFigure.js';

const rect = { left: 100, top: 100, width: 100, height: 100 };

test('the figure looks towards the pointer, gently and within limits', () => {
  assert.deepEqual(lookTowards(rect, 150, 150), { x: 0, y: 0 });
  assert.deepEqual(lookTowards(rect, 5000, 150), { x: 7, y: 0 });
  assert.deepEqual(lookTowards(rect, 150, -5000), { x: 0, y: -6 });
  assert.ok(lookTowards(rect, 200, 150).x < 7);
});

test('the figure follows the caret from the start to the end of the field', () => {
  assert.equal(lookAtText(0, 300).x, -7);
  assert.equal(lookAtText(150, 300).x, 0);
  assert.equal(lookAtText(900, 300).x, 7);
  assert.equal(lookAtText(0, 0).x, -7);
});

test('one mood at a time, the most important one wins', () => {
  assert.equal(figureMood({}), 'open');
  assert.equal(figureMood({ secret: true }), 'closed');
  assert.equal(figureMood({ secret: true, revealed: true }), 'peeking');
  assert.equal(figureMood({ revealed: true }), 'open');
  assert.equal(figureMood({ secret: true, matching: true }), 'pleased');
  assert.equal(figureMood({ secret: true, matching: true, error: true }), 'puzzled');
  assert.equal(figureMood({ error: true, busy: true }), 'reading');
  assert.equal(figureMood({ busy: true, done: true }), 'happy');
});
