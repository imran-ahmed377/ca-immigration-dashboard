/**
 * Unit tests for the pure parts of site/assets/insight-parts.js, run by Node's built-in test
 * runner. The module only touches the page when its builders are called.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { countOf } from "../../site/assets/insight-parts.js";

test("counts keep their number and noun together", () => {
  assert.equal(countOf(1, "draw", "draws"), "1 draw");
  assert.equal(countOf(0, "draw", "draws"), "0 draws");
  assert.equal(countOf(1234, "round", "rounds"), "1,234 rounds");
});
