/**
 * Unit tests for site/assets/filters.js, run by Node's built-in test runner.
 * `pytest` runs them through tests/test_js.py, or run them directly with
 * `node --test tests/js/*.test.mjs` (Node 22 or later).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  ALL,
  MAX_QUERY_LENGTH,
  availableTags,
  filtersToSearch,
  isFiltered,
  matchesFilters,
  normalizeText,
  parseFilters,
} from "../../site/assets/filters.js";

const ALLOWED = {
  jurisdictions: [ALL, "federal", "ontario"],
  tags: ["express-entry", "oinp", "pnp"],
};
const NO_FILTERS = { jurisdiction: ALL, tags: [], query: "" };
const ONTARIO_ITEM = {
  jurisdiction: "ontario",
  tags: ["oinp", "pnp"],
  title: "OINP opens a new Employer Job Offer stream",
  summary: "Candidates already living in Québec can also apply.",
};
const FEDERAL_ITEM = {
  jurisdiction: "federal",
  tags: ["express-entry"],
  title: "Express Entry draw for French speakers",
};

test("an empty query string means no filters", () => {
  assert.deepEqual(parseFilters("", ALLOWED), NO_FILTERS);
  assert.equal(isFiltered(NO_FILTERS), false);
});

test("parseFilters reads every parameter", () => {
  const search = "?jurisdiction=ontario&tag=pnp&tag=oinp&q=new+stream";
  assert.deepEqual(parseFilters(search, ALLOWED), {
    jurisdiction: "ontario",
    tags: ["oinp", "pnp"],
    query: "new stream",
  });
});

test("parseFilters drops values the page doesn't offer", () => {
  const search = "?jurisdiction=quebec&tag=unknown&tag=pnp&tag=pnp&other=1";
  assert.deepEqual(parseFilters(search, ALLOWED), { ...NO_FILTERS, tags: ["pnp"] });
});

test("parseFilters cuts a long search to the search box's limit", () => {
  const filters = parseFilters(`?q=${"a".repeat(MAX_QUERY_LENGTH + 50)}`, ALLOWED);
  assert.equal(filters.query.length, MAX_QUERY_LENGTH);
});

test("filtersToSearch leaves out default values", () => {
  assert.equal(filtersToSearch(NO_FILTERS), "");
  assert.equal(filtersToSearch({ ...NO_FILTERS, query: "   " }), "");
  assert.equal(filtersToSearch({ ...NO_FILTERS, jurisdiction: "federal" }), "?jurisdiction=federal");
});

test("filters survive a round trip through the URL", () => {
  const filters = { jurisdiction: "federal", tags: ["express-entry", "pnp"], query: "work & study?" };
  assert.deepEqual(parseFilters(filtersToSearch(filters), ALLOWED), filters);
});

test("isFiltered notices each kind of filter, but not a blank search", () => {
  assert.equal(isFiltered({ ...NO_FILTERS, jurisdiction: "ontario" }), true);
  assert.equal(isFiltered({ ...NO_FILTERS, tags: ["pnp"] }), true);
  assert.equal(isFiltered({ ...NO_FILTERS, query: "pgwp" }), true);
  assert.equal(isFiltered({ ...NO_FILTERS, query: " \t " }), false);
});

test("with no filters every item matches", () => {
  assert.equal(matchesFilters(ONTARIO_ITEM, NO_FILTERS), true);
  assert.equal(matchesFilters(FEDERAL_ITEM, NO_FILTERS), true);
});

test("the jurisdiction filter keeps only that jurisdiction", () => {
  const ontario = { ...NO_FILTERS, jurisdiction: "ontario" };
  assert.equal(matchesFilters(ONTARIO_ITEM, ontario), true);
  assert.equal(matchesFilters(FEDERAL_ITEM, ontario), false);
});

test("an item matches if it has any selected tag", () => {
  assert.equal(matchesFilters(ONTARIO_ITEM, { ...NO_FILTERS, tags: ["express-entry", "pnp"] }), true);
  assert.equal(matchesFilters(ONTARIO_ITEM, { ...NO_FILTERS, tags: ["express-entry"] }), false);
});

test("search needs every word, in any order and any case", () => {
  assert.equal(matchesFilters(ONTARIO_ITEM, { ...NO_FILTERS, query: "STREAM oinp" }), true);
  assert.equal(matchesFilters(ONTARIO_ITEM, { ...NO_FILTERS, query: "stream federal" }), false);
});

test("search ignores accents in the text and in the query", () => {
  assert.equal(matchesFilters(ONTARIO_ITEM, { ...NO_FILTERS, query: "quebec" }), true);
  const plain = { ...FEDERAL_ITEM, title: "Quebec selection" };
  assert.equal(matchesFilters(plain, { ...NO_FILTERS, query: "Québec" }), true);
});

test("search covers the summary, and works for items without one", () => {
  assert.equal(matchesFilters(ONTARIO_ITEM, { ...NO_FILTERS, query: "candidates" }), true);
  assert.equal(matchesFilters(FEDERAL_ITEM, { ...NO_FILTERS, query: "french" }), true);
  assert.equal(matchesFilters(FEDERAL_ITEM, { ...NO_FILTERS, query: "undefined" }), false);
});

test("all filters must pass together", () => {
  const filters = { jurisdiction: "ontario", tags: ["pnp"], query: "employer" };
  assert.equal(matchesFilters(ONTARIO_ITEM, filters), true);
  assert.equal(matchesFilters(ONTARIO_ITEM, { ...filters, query: "draw" }), false);
});

test("availableTags lists each tag once, in alphabetical order", () => {
  assert.deepEqual(availableTags([ONTARIO_ITEM, FEDERAL_ITEM, ONTARIO_ITEM]), [
    "express-entry",
    "oinp",
    "pnp",
  ]);
  assert.deepEqual(availableTags([]), []);
});

test("normalizeText lowers case and removes accents", () => {
  assert.equal(normalizeText("Québec ÉTÉ Niño Ça"), "quebec ete nino ca");
});
