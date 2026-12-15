/**
 * Unit tests for site/assets/scales.js, run by Node's built-in test runner.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { dateTicks, labelStep, linearScale, niceTicks } from "../../site/assets/scales.js";

/**
 * Check that ticks are round numbers, evenly spaced, and cover a range.
 * @param {number[]} ticks
 * @param {number} min
 * @param {number} max
 * @param {number} maxTicks
 * @returns {void}
 */
function assertNiceTicks(ticks, min, max, maxTicks) {
  assert.ok(ticks.length >= 2 && ticks.length <= maxTicks, `${ticks.length} ticks`);
  assert.ok(ticks[0] <= min && ticks[ticks.length - 1] >= max, String(ticks));
  const step = ticks[1] - ticks[0];
  const mantissa = step / 10 ** Math.floor(Math.log10(step));
  assert.ok([1, 2, 5].some((m) => Math.abs(m - mantissa) < 1e-9), `step ${step}`);
  ticks.forEach((tick, i) => assert.ok(Math.abs(tick - (ticks[0] + i * step)) < 1e-9));
}

test("linearScale maps the ends and everything between", () => {
  const y = linearScale(0, 200, 236, 24);
  assert.equal(y(0), 236);
  assert.equal(y(200), 24);
  assert.equal(y(100), 130);
});

test("linearScale puts a zero-width domain in the middle of the range", () => {
  assert.equal(linearScale(5, 5, 0, 100)(5), 50);
});

test("niceTicks gives round steps for invitations per year", () => {
  assert.deepEqual(niceTicks(0, 164727, 5), [0, 50000, 100000, 150000, 200000]);
});

test("niceTicks covers CRS ranges with few round ticks", () => {
  for (const [min, max] of [
    [507, 550],
    [667, 855],
    [379, 481],
    [169, 547],
    [886, 886],
  ]) {
    assertNiceTicks(niceTicks(min, max, 5), min, max, 5);
  }
});

test("niceTicks never goes over its limit", () => {
  for (let max = 1; max < 2000; max += 37) {
    assertNiceTicks(niceTicks(0, max, 4), 0, max, 4);
  }
});

test("dateTicks spaces months as closely as the width allows", () => {
  const start = Date.UTC(2024, 11, 15);
  const end = Date.UTC(2026, 11, 9);
  const ticks = dateTicks(start, end, 4);
  assert.deepEqual(
    ticks.map((t) => new Date(t.time).toISOString().slice(0, 7)),
    ["2025-01", "2025-07", "2026-01", "2026-07"],
  );
  assert.ok(ticks.every((t) => !t.yearly));
});

test("dateTicks falls back to whole years over a long range", () => {
  const ticks = dateTicks(Date.UTC(2015, 0, 31), Date.UTC(2026, 11, 14), 6);
  assert.deepEqual(
    ticks.map((t) => new Date(t.time).getUTCFullYear()),
    [2016, 2018, 2020, 2022, 2024, 2026],
  );
  assert.ok(ticks.every((t) => t.yearly));
});

test("dateTicks includes a start that falls on the first of a month", () => {
  const ticks = dateTicks(Date.UTC(2025, 0, 1), Date.UTC(2025, 11, 31), 2);
  assert.equal(new Date(ticks[0].time).toISOString().slice(0, 10), "2025-01-01");
});

test("labelStep skips labels only when they would overlap", () => {
  assert.equal(labelStep(50, 40), 1);
  assert.equal(labelStep(25, 40), 2);
  assert.equal(labelStep(0, 40), 40);
});
