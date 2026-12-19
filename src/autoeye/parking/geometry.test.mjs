import test from 'node:test';
import assert from 'node:assert/strict';
import {
  imageRect,
  normalizedPoint,
  originalOffset,
  runAt,
} from './geometry.js';
test('selection subtracts contain letterboxing for landscape and portrait previews', () => {
  const wide = imageRect(800, 600, 1920, 1080);
  assert.deepEqual(wide, { x: 0, y: 75, width: 800, height: 450 });
  assert.equal(normalizedPoint(400, 30, wide), null);
  assert.deepEqual(normalizedPoint(200, 300, wide), [0.25, 0.5]);
  const portrait = imageRect(800, 600, 1080, 1920);
  assert.deepEqual(normalizedPoint(400, 300, portrait), [0.5, 0.5]);
  assert.equal(normalizedPoint(20, 300, portrait), null);
});
test('32x preserves original offsets and gaps never select phantom footage', () => {
  const run = { start_ms: 18000, end_ms: 40000, speed: 32 };
  assert.equal(originalOffset(run, 0.5), 34000);
  assert.equal(originalOffset(run, 20), 40000);
  assert.equal(runAt([{ start_ms: 0, end_ms: 12000 }, run], 15000), undefined);
  assert.equal(runAt([run], 18000), run);
});
