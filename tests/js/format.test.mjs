/**
 * Unit tests for site/assets/format.js, run by Node's built-in test runner.
 * tests/test_js.py runs them with TZ=America/Vancouver, west of UTC, where a date
 * handled in the wrong time zone shows the day before.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  formatCalendarDate,
  formatCompact,
  formatDate,
  formatDecimal,
  formatMonthYear,
  formatNumber,
  formatPercent,
  formatYear,
  parseCalendarDate,
  parseTimestamp,
} from "../../site/assets/format.js";

const WEST_OF_UTC = new Date(Date.UTC(2026, 11, 7)).getTimezoneOffset() > 0;

test("parseTimestamp reads the pipeline's timestamps", () => {
  assert.equal(parseTimestamp("2026-12-07T17:34:26Z").toISOString(), "2026-12-07T17:34:26.000Z");
});

test("parseTimestamp rejects anything else", () => {
  for (const value of ["2026-12-07", "2026-12-07T17:34:26+00:00", "2026-13-45T00:00:00Z", "", null, 42]) {
    assert.equal(parseTimestamp(value), null, String(value));
  }
});

test("parseCalendarDate gives midnight UTC on that day", () => {
  assert.equal(parseCalendarDate("2026-12-07").toISOString(), "2026-12-07T00:00:00.000Z");
});

test("parseCalendarDate rejects anything else", () => {
  for (const value of ["2026-12-07T00:00:00Z", "2026-13-45", "Dec 7", undefined]) {
    assert.equal(parseCalendarDate(value), null, String(value));
  }
});

test(
  "a draw date keeps its calendar day west of UTC",
  { skip: !WEST_OF_UTC && "needs a time zone west of UTC, such as TZ=America/Vancouver" },
  () => {
    const date = parseCalendarDate("2026-12-07");
    assert.match(formatCalendarDate(date), /^Dec\.? 7, 2026$/);
    // Formatting the same moment in local time shows the day before, which is the bug
    // formatCalendarDate exists to avoid.
    assert.match(formatDate(date), /^Dec\.? 6, 2026$/);
  },
);

test("formatNumber adds thousands separators", () => {
  assert.equal(formatNumber(6000), "6,000");
  assert.equal(formatNumber(717), "717");
  assert.equal(formatNumber(1234567), "1,234,567");
});

test("formatCompact shortens large numbers for chart axes", () => {
  assert.equal(formatCompact(50000), "50K");
  assert.equal(formatCompact(150000), "150K");
  assert.equal(formatCompact(800), "800");
});

test("formatDecimal keeps at most one decimal", () => {
  assert.equal(formatDecimal(5.04), "5");
  assert.equal(formatDecimal(4.46), "4.5");
});

test("formatPercent shows a ratio as a whole percentage", () => {
  assert.equal(formatPercent(0.6), "60%");
  assert.equal(formatPercent(0.004), "0%");
});

test("axis dates stay on their UTC month and year in any time zone", () => {
  const newYear = new Date(Date.UTC(2025, 0, 1));
  assert.match(formatMonthYear(newYear), /^Jan\.? 2025$/);
  assert.equal(formatYear(newYear), "2025");
});
