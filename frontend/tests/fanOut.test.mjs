import assert from 'node:assert/strict';
import test from 'node:test';
import { fanKeyframes, fanPose } from '../src/utils/fanOut.js';

test('sheets fan out symmetrically around an upright middle', () => {
  const poses = [0, 1, 2, 3, 4].map(index => fanPose(index, 5));
  assert.equal(poses[2].turn, 0);
  assert.equal(poses[2].y, 0);
  assert.equal(poses[0].turn, -poses[4].turn);
  assert.equal(poses[0].x, -poses[4].x);
  assert.ok(poses[0].turn < poses[1].turn && poses[1].turn < 0);
  assert.ok(fanPose(9, 10).turn <= 27);
});

test('every sheet starts on the shared stack and ends on its own place', () => {
  for (const count of [2, 3, 10]) {
    for (let index = 0; index < count; index += 1) {
      const frames = fanKeyframes(index, count, -300, -40);
      assert.match(frames[1].transform, /^translate\(-300px, -40px\) rotate\(0deg\)/);
      assert.equal(frames.at(-1).transform, 'translate(0px, 0px) rotate(0deg)');
      const offsets = frames.map(frame => frame.offset);
      assert.deepEqual(offsets, [...offsets].sort((a, b) => a - b));
    }
  }
});
