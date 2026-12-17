/**
 * Unit tests for site/assets/insights.js, run by Node's built-in test runner.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  GROUPS,
  classify,
  cutoffSeries,
  recentPrograms,
  yearToDate,
  yearlyInvitations,
} from "../../site/assets/insights.js";

const NOW = Date.parse("2026-12-15T12:00:00Z");

/**
 * Build a draw as draws.json stores it.
 * @param {string} date
 * @param {string} category
 * @param {number} [invitations]
 * @param {number} [crs]
 * @param {string} [round]
 * @returns {{date: string, category: string, invitations: number, crs_cutoff: number, round: string}}
 */
function draw(date, category, invitations = 1000, crs = 500, round = "1") {
  return { date, category, invitations, crs_cutoff: crs, round };
}

// Every program name in draws.json on 2026-12-15, with the group and name it should get.
const KNOWN_NAMES = [
  ["No Program Specified", "general", "General (all programs)"],
  ["General", "general", "General (all programs)"],
  ["Canadian Experience Class", "cec", "Canadian Experience Class"],
  ["Provincial Nominee Program", "pnp", "Provincial Nominee Program"],
  ["French language proficiency (Version 1)", "french", "French-language proficiency"],
  ["French-Language proficiency 2026-Version 2", "french", "French-language proficiency"],
  ["Federal Skilled Trades", "targeted", "Federal Skilled Trades"],
  ["Federal Skilled Worker", "targeted", "Federal Skilled Worker"],
  ["Healthcare occupations (Version 1)", "targeted", "Healthcare and social services"],
  ["Healthcare and social services occupations (Version 2)", "targeted", "Healthcare and social services"],
  ["Healthcare and Social Services Occupations, 2026-Version 3", "targeted", "Healthcare and social services"],
  ["Physicians with Canadian Work Experience, 2026-Version 1", "targeted", "Physicians with Canadian work experience"],
  ["Senior managers with Canadian Work Experience, 2026-Version 1", "targeted", "Senior managers with Canadian work experience"],
  ["STEM occupations (Version 1)", "targeted", "STEM occupations"],
  ["STEM occupations, 2026-Version 3", "targeted", "STEM occupations"],
  ["Trade occupations (Version 1)", "targeted", "Trade occupations"],
  ["Trade occupations (Version 2)", "targeted", "Trade occupations"],
  ["Trades Occupations, 2026-Version 3", "targeted", "Trade occupations"],
  ["Transport occupations (Version 1)", "targeted", "Transport occupations"],
  ["Transport Occupations, 2026-Version 2", "targeted", "Transport occupations"],
  ["Agriculture and agri-food occupations (Version 1)", "targeted", "Agriculture and agri-food occupations"],
  ["Education occupations (Version 1)", "targeted", "Education occupations"],
  ["Skilled Military Recruits, 2026-Version 1", "targeted", "Skilled military recruits"],
];

test("every program name in the data gets its group and a stable name", () => {
  for (const [category, group, name] of KNOWN_NAMES) {
    assert.deepEqual(classify(category), { name, group }, category);
  }
});

test("an unknown program name loses its version label and counts as targeted", () => {
  assert.deepEqual(classify("Research occupations, 2027-Version 1"), {
    name: "Research occupations",
    group: "targeted",
  });
  assert.deepEqual(classify("Business occupations (Version 4)"), {
    name: "Business occupations",
    group: "targeted",
  });
});

test("the groups are the five chart series, in their colour order", () => {
  assert.deepEqual(
    GROUPS.map((g) => g.id),
    ["general", "cec", "pnp", "targeted", "french"],
  );
});

test("yearly totals run without gaps and split each year by group", () => {
  const years = yearlyInvitations([
    draw("2017-03-01", "Canadian Experience Class", 300),
    draw("2015-02-01", "No Program Specified", 100),
    draw("2015-06-01", "Provincial Nominee Program", 50),
  ]);
  assert.deepEqual(
    years.map((y) => [y.year, y.total]),
    [
      [2015, 150],
      [2016, 0],
      [2017, 300],
    ],
  );
  assert.deepEqual(years[0].groups, { general: 100, cec: 0, pnp: 50, targeted: 0, french: 0 });
});

test("yearly totals of no draws are empty", () => {
  assert.deepEqual(yearlyInvitations([]), []);
});

test("this year so far is compared with the same dates last year", () => {
  const draws = [
    draw("2026-12-14", "Canadian Experience Class", 3000),
    draw("2026-01-07", "Provincial Nominee Program", 500),
    draw("2025-12-15", "Canadian Experience Class", 2000),
    draw("2025-12-16", "Canadian Experience Class", 9999),
    draw("2024-12-01", "Canadian Experience Class", 7777),
  ];
  assert.deepEqual(yearToDate(draws, NOW), {
    year: 2026,
    current: { rounds: 2, invitations: 3500 },
    previous: { rounds: 1, invitations: 2000 },
  });
});

test("on February 29 last year's period ends on February 28", () => {
  const leapDay = Date.parse("2028-02-29T12:00:00Z");
  const draws = [draw("2027-02-28", "General", 10), draw("2027-03-01", "General", 20)];
  assert.deepEqual(yearToDate(draws, leapDay).previous, { rounds: 1, invitations: 10 });
});

test("a cut-off series has one group's rounds since a date, oldest first", () => {
  // draws.json lists the newest round first, including rounds on the same day.
  const draws = [
    draw("2026-12-09", "Canadian Experience Class", 3000, 524, "458"),
    draw("2026-12-09", "Provincial Nominee Program", 400, 700, "457"),
    draw("2026-06-02", "Canadian Experience Class", 3000, 530, "420"),
    draw("2026-06-02", "Canadian Experience Class", 3000, 531, "419"),
    draw("2024-12-14", "Canadian Experience Class", 3000, 540, "330"),
  ];
  const rounds = cutoffSeries(draws, "cec", "2024-12-15").map((d) => d.round);
  assert.deepEqual(rounds, ["419", "420", "458"]);
  assert.equal(cutoffSeries(draws, "cec", null).length, 4);
  assert.equal(cutoffSeries(draws, "general", null).length, 0);
});

test("the last 12 months merge versions of a program and rank by invitations, then name", () => {
  const draws = [
    draw("2026-12-01", "French-Language proficiency 2026-Version 2", 4000),
    draw("2026-02-01", "French language proficiency (Version 1)", 1000),
    draw("2026-11-01", "Provincial Nominee Program", 6000),
    draw("2026-10-01", "Canadian Experience Class", 5000),
    draw("2025-12-15", "Canadian Experience Class", 99999),
  ];
  assert.deepEqual(recentPrograms(draws, NOW), [
    { name: "Provincial Nominee Program", group: "pnp", rounds: 1, invitations: 6000 },
    { name: "Canadian Experience Class", group: "cec", rounds: 1, invitations: 5000 },
    { name: "French-language proficiency", group: "french", rounds: 2, invitations: 5000 },
  ]);
});
