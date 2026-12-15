/**
 * Unit tests for site/assets/paging.js, run by Node's built-in test runner.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { DRAWS_PAGE, NEWS_PAGE, countText, nextCount } from "../../site/assets/paging.js";

test("both lists start with their 10 most recent items (SPEC W2, W4)", () => {
  assert.equal(DRAWS_PAGE, 10);
  assert.equal(NEWS_PAGE, 10);
});

test("each View more adds a page", () => {
  assert.equal(nextCount(0, 460, 10), 10);
  assert.equal(nextCount(10, 460, 10), 20);
});

test("View more never goes past the last item", () => {
  assert.equal(nextCount(450, 455, 10), 455);
  assert.equal(nextCount(0, 4, 10), 4);
  assert.equal(nextCount(0, 0, 10), 0);
});

test("the count says how many show out of how many there are", () => {
  assert.equal(countText(10, 460, "round", "rounds"), "Showing 10 of 460 rounds");
  assert.equal(countText(1, 1, "news item", "news items"), "Showing 1 of 1 news item");
  assert.equal(countText(10, 1250, "round", "rounds"), "Showing 10 of 1,250 rounds");
});
