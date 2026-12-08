/**
 * Unit tests for site/assets/health.js, run by Node's built-in test runner.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { SKIPPED, STALE_AFTER_HOURS, checkHealth, healthMessage } from "../../site/assets/health.js";

const NOW = Date.parse("2026-12-08T12:00:00Z");
const HOUR = 60 * 60 * 1000;
const FRESH = "2026-12-08T08:00:00Z";
const STALE = "2026-12-01T00:00:00Z";

/**
 * Build one source status as meta.json lists it.
 * @param {string} id
 * @param {string} status
 * @param {string | null} lastSuccessAt
 * @returns {{id: string, status: string, last_success_at: string | null}}
 */
function source(id, status, lastSuccessAt) {
  return { id, status, last_success_at: lastSuccessAt };
}

test("fresh sources need no banner", () => {
  const health = checkHealth([source("a", "ok", FRESH), source("b", "error", FRESH)], NOW);
  assert.deepEqual(health, { checked: 2, stale: [] });
  assert.equal(healthMessage(health), null);
});

test("a source that last succeeded more than 48 hours ago is out of date", () => {
  const health = checkHealth([source("a", "ok", FRESH), source("b", "error", STALE)], NOW);
  assert.deepEqual(health, { checked: 2, stale: ["b"] });
});

test("exactly 48 hours is still fresh, and a second more is not", () => {
  const limit = new Date(NOW - STALE_AFTER_HOURS * HOUR).toISOString().replace(".000Z", "Z");
  const justOver = new Date(NOW - STALE_AFTER_HOURS * HOUR - 1000).toISOString().replace(".000Z", "Z");
  assert.deepEqual(checkHealth([source("a", "error", limit)], NOW).stale, []);
  assert.deepEqual(checkHealth([source("a", "error", justOver)], NOW).stale, ["a"]);
});

test("a source that never succeeded is out of date", () => {
  assert.deepEqual(checkHealth([source("a", "error", null)], NOW).stale, ["a"]);
});

test("skipped sources are ignored, because they are disabled or weren't run", () => {
  const sources = [source("a", "ok", FRESH), source("b", SKIPPED, STALE), source("c", SKIPPED, null)];
  assert.deepEqual(checkHealth(sources, NOW), { checked: 1, stale: [] });
});

test("the message counts the out-of-date sources", () => {
  const one = healthMessage({ checked: 6, stale: ["a"] });
  const two = healthMessage({ checked: 6, stale: ["a", "b"] });
  assert.match(one, /^Partly out of date: 1 of 6 sources hasn't updated for more than 48 hours\./);
  assert.match(two, /^Partly out of date: 2 of 6 sources haven't updated/);
});

test("when every source is out of date, the message says the whole page is", () => {
  assert.match(healthMessage({ checked: 3, stale: ["a", "b", "c"] }), /^Out of date: this page/);
});
