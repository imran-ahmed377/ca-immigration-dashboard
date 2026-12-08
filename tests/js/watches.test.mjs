/**
 * Unit tests for site/assets/watches.js, run by Node's built-in test runner.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { RECENT_CHANGE_DAYS, orderWatchedPages } from "../../site/assets/watches.js";

const NOW = Date.parse("2026-12-08T12:00:00Z");
const DAY = 24 * 60 * 60 * 1000;

/**
 * Build a watched page as watches.json lists it, with only the fields the order reads.
 * @param {string} name
 * @param {string | null} lastChangedAt
 * @returns {{name: string, last_changed_at: string | null}}
 */
function page(name, lastChangedAt) {
  return { name, last_changed_at: lastChangedAt };
}

/**
 * Format a time in milliseconds as the pipeline writes timestamps.
 * @param {number} ms
 * @returns {string}
 */
function timestamp(ms) {
  return new Date(ms).toISOString().replace(".000Z", "Z");
}

test("every page is listed, even those that never changed", () => {
  const entries = orderWatchedPages([page("OINP main page", null)], NOW);
  assert.equal(entries.length, 1);
  assert.equal(entries[0].changedAt, null);
  assert.equal(entries[0].recent, false);
});

test("pages are ordered by latest change, then never-changed pages by name", () => {
  const pages = [
    page("Z never", null),
    page("Old change", "2026-01-05T00:00:00Z"),
    page("A never", null),
    page("New change", "2026-12-07T09:00:00Z"),
  ];
  const names = orderWatchedPages(pages, NOW).map((entry) => entry.page.name);
  assert.deepEqual(names, ["New change", "Old change", "A never", "Z never"]);
});

test("a change within 14 days is recent, including exactly 14 days ago", () => {
  const limit = NOW - RECENT_CHANGE_DAYS * DAY;
  const pages = [page("edge", timestamp(limit)), page("older", timestamp(limit - 1000))];
  const recent = Object.fromEntries(
    orderWatchedPages(pages, NOW).map((entry) => [entry.page.name, entry.recent]),
  );
  assert.deepEqual(recent, { edge: true, older: false });
});

test("the input list is left unchanged", () => {
  const pages = [page("b", null), page("a", null)];
  orderWatchedPages(pages, NOW);
  assert.deepEqual(pages.map((p) => p.name), ["b", "a"]);
});
