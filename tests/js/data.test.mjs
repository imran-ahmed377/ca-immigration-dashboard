/**
 * Unit tests for site/assets/data.js, run by Node's built-in test runner.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  DataError,
  isCount,
  isRecord,
  isText,
  isWebUrl,
  keepValid,
  listField,
} from "../../site/assets/data.js";

test("a file's list is returned as it is", () => {
  const draws = [{ round: "1" }];
  assert.equal(listField({ draws }, "draws", "draws.json"), draws);
});

test("a file without its list is a DataError naming the file", () => {
  for (const data of [null, [], "text", { draws: {} }, { items: [] }]) {
    assert.throws(() => listField(data, "draws", "draws.json"), {
      name: "DataError",
      message: 'draws.json has no "draws" list',
    });
  }
  assert.ok(new DataError("x") instanceof Error);
});

test("only records that pass the check are kept, in order", () => {
  const records = [1, "a", 2, null, 3];
  const warnings = [];
  const original = console.warn;
  console.warn = (message) => warnings.push(message);
  try {
    assert.deepEqual(keepValid(records, Number.isInteger, "file.json"), [1, 2, 3]);
  } finally {
    console.warn = original;
  }
  assert.deepEqual(warnings, ["Skipped 2 malformed record(s) in file.json"]);
});

test("a record is a plain object", () => {
  assert.equal(isRecord({}), true);
  for (const value of [null, [], "x", 1, undefined]) {
    assert.equal(isRecord(value), false);
  }
});

test("text must be a non-empty string", () => {
  assert.equal(isText("a"), true);
  for (const value of ["", 1, null, undefined, ["a"]]) {
    assert.equal(isText(value), false);
  }
});

test("a count is a whole number of zero or more", () => {
  assert.equal(isCount(0), true);
  assert.equal(isCount(1500), true);
  for (const value of [-1, 1.5, "5", null, Number.NaN]) {
    assert.equal(isCount(value), false);
  }
});

test("only http and https addresses may become links", () => {
  assert.equal(isWebUrl("https://www.ontario.ca/page/x#a"), true);
  assert.equal(isWebUrl("http://example.com"), true);
  for (const value of ["javascript:alert(1)", "data:text/html,x", "/page", "", null, 7]) {
    assert.equal(isWebUrl(value), false);
  }
});
