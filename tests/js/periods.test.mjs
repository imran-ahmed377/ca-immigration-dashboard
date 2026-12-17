/**
 * Unit tests for site/assets/periods.js, run by Node's built-in test runner.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  averageDaysBetweenDraws,
  describeCount,
  describePercent,
  isoDate,
  lastTwelveMonths,
  latestDraw,
  shiftYears,
  splitYearToDate,
  yearOf,
} from "../../site/assets/periods.js";

const NOW = Date.parse("2026-12-15T12:00:00Z");

/**
 * Build a dated record, as either page's draws are.
 * @param {string} date
 * @param {string} [name]
 * @returns {{date: string, name: string}}
 */
function dated(date, name = "") {
  return { date, name };
}

test("this year so far is split from the same dates last year", () => {
  const dates = ["2026-12-14", "2026-12-16", "2026-01-07", "2025-12-15", "2025-12-16", "2024-12-01"];
  const split = splitYearToDate(dates.map((date) => dated(date)), NOW);
  assert.equal(split.year, 2026);
  assert.deepEqual(split.current.map((d) => d.date), ["2026-12-14", "2026-01-07"]);
  assert.deepEqual(split.previous.map((d) => d.date), ["2025-12-15"]);
});

test("on February 29 last year's period ends on February 28", () => {
  const leapDay = Date.parse("2028-02-29T12:00:00Z");
  const split = splitYearToDate([dated("2027-02-28"), dated("2027-03-01")], leapDay);
  assert.deepEqual(split.previous.map((d) => d.date), ["2027-02-28"]);
});

test("the last 12 months start the day after the same date last year", () => {
  const draws = [dated("2026-12-15"), dated("2025-12-16"), dated("2025-12-15")];
  assert.deepEqual(lastTwelveMonths(draws, NOW).map((d) => d.date), ["2026-12-15", "2025-12-16"]);
});

test("the latest draw is found by date, with the whole days since", () => {
  const draws = [dated("2026-12-01", "A"), dated("2026-12-14", "B"), dated("2026-11-30", "C")];
  const latest = latestDraw(draws, NOW);
  assert.equal(latest.draw.name, "B");
  assert.equal(latest.days, 1);
});

test("of several draws on the latest day, the first given is the latest", () => {
  const draws = [dated("2026-12-14", "first"), dated("2026-12-14", "second")];
  assert.equal(latestDraw(draws, NOW).draw.name, "first");
});

test("a draw dated later than today in UTC counts as zero days ago", () => {
  assert.equal(latestDraw([dated("2026-12-16")], NOW).days, 0);
});

test("the average gap counts each draw day once, over the last 12 months", () => {
  const draws = ["2026-12-11", "2026-12-11", "2026-12-01", "2026-11-21", "2025-01-01"];
  assert.equal(averageDaysBetweenDraws(draws.map((date) => dated(date)), NOW), 10);
});

test("the average gap needs two draw days", () => {
  assert.equal(averageDaysBetweenDraws([dated("2026-12-11"), dated("2026-12-11")], NOW), null);
  assert.equal(averageDaysBetweenDraws([], NOW), null);
});

test("shiftYears keeps the calendar date, and moves February 29 to March 1", () => {
  assert.equal(shiftYears(NOW, -2), "2024-12-15");
  assert.equal(shiftYears(Date.parse("2028-02-29T00:00:00Z"), -1), "2027-03-01");
});

test("dates are calendar dates in UTC", () => {
  assert.equal(isoDate(Date.parse("2026-12-31T23:59:59Z")), "2026-12-31");
  assert.equal(yearOf("2026-01-01"), 2026);
});

test("changes are described in words, not colour", () => {
  assert.equal(describePercent(160, 100, 2025), "Up 60% from the same period of 2025");
  assert.equal(describePercent(75, 100, 2025), "Down 25% from the same period of 2025");
  assert.equal(describePercent(1001, 1000, 2025), "No change from the same period of 2025");
  assert.equal(describePercent(5, 0, 2025), "None in the same period of 2025");
  assert.equal(describeCount(71, 56, 2025), "15 more than the same period of 2025");
  assert.equal(describeCount(1, 3, 2025), "2 fewer than the same period of 2025");
  assert.equal(describeCount(4, 4, 2025), "No change from the same period of 2025");
});
