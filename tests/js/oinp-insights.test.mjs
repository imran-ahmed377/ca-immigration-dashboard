/**
 * Unit tests for site/assets/oinp-insights.js, run by Node's built-in test runner.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { STREAMS } from "../../site/assets/oinp-data.js";
import {
  DRAW_TYPES,
  describeUnknown,
  drawType,
  oinpYearToDate,
  recentTypes,
  streamDays,
  streamDraws,
  streamType,
  tally,
  typeLabel,
  typesIn,
  yearlyInvitations,
} from "../../site/assets/oinp-insights.js";

const NOW = Date.parse("2026-12-17T12:00:00Z");

/**
 * Build a draw as oinp_draws.json stores it.
 * @param {string} date
 * @param {string[]} streams
 * @param {number | null} [invitations]
 * @param {object[]} [cutoffs]
 * @param {string} [title]
 * @returns {object}
 */
function draw(date, streams, invitations = 100, cutoffs = [], title = "A draw") {
  return { id: `${date}-x`, date, title, url: "https://example.org/", invitations, streams, cutoffs };
}

test("the draw types are the chart series, in their colour order", () => {
  assert.deepEqual(
    DRAW_TYPES.map((t) => t.id),
    ["employer", "graduate", "workforce", "entrepreneur", "other"],
  );
});

test("every known stream belongs to exactly one named draw type", () => {
  for (const stream of Object.keys(STREAMS)) {
    const types = DRAW_TYPES.filter((t) => t.streams.includes(stream));
    assert.equal(types.length, 1, stream);
    assert.notEqual(types[0].id, "other", stream);
  }
});

test("a draw's type is the family of its first stream", () => {
  assert.equal(drawType(draw("2026-01-01", ["international-student", "foreign-worker"])), "employer");
  assert.equal(drawType(draw("2026-01-01", ["phd-graduate"])), "graduate");
  assert.equal(drawType(draw("2026-01-01", ["workforce-priority"])), "workforce");
  assert.equal(drawType(draw("2026-01-01", ["startup-visa", "foreign-worker"])), "other");
  assert.equal(streamType("in-demand-skills"), "employer");
  assert.equal(streamType("entrepreneur"), "entrepreneur");
  assert.equal(streamType("startup-visa"), "other");
  assert.equal(typeLabel("graduate"), "Masters and PhD Graduate");
  assert.equal(typeLabel("unknown"), "unknown");
});

test("only the types some draw has are listed, in colour order", () => {
  const draws = [draw("2026-01-02", ["workforce-priority"]), draw("2026-01-01", ["foreign-worker"])];
  assert.deepEqual(
    typesIn(draws).map((t) => t.id),
    ["employer", "workforce"],
  );
});

test("a tally counts every draw but adds up only the numbers given", () => {
  const draws = [draw("2026-01-01", ["foreign-worker"], 300), draw("2026-01-01", ["foreign-worker"], null)];
  assert.deepEqual(tally(draws), { draws: 2, invitations: 300, unknown: 1 });
  assert.deepEqual(tally([]), { draws: 0, invitations: 0, unknown: 0 });
});

test("this year so far is compared with the same dates last year", () => {
  const draws = [
    draw("2026-12-01", ["workforce-priority"], 1798),
    draw("2026-02-02", ["foreign-worker"], 129),
    draw("2025-12-17", ["foreign-worker"], 50),
    draw("2025-12-18", ["foreign-worker"], 9999),
    draw("2025-06-03", ["foreign-worker"], null),
  ];
  assert.deepEqual(oinpYearToDate(draws, NOW), {
    year: 2026,
    current: { draws: 2, invitations: 1927, unknown: 0 },
    previous: { draws: 2, invitations: 50, unknown: 1 },
  });
});

test("years run without gaps from the first draw to this year, split by type", () => {
  const draws = [
    draw("2026-12-01", ["workforce-priority"], 1000),
    draw("2026-04-22", ["masters-graduate", "phd-graduate"], 200),
    draw("2025-06-03", ["foreign-worker"], null),
    draw("2023-07-28", ["entrepreneur"], 11),
    draw("2023-05-09", ["foreign-worker"], 400),
  ];
  const years = yearlyInvitations(draws, Date.parse("2027-01-05T00:00:00Z"));
  assert.deepEqual(
    years.map((y) => [y.year, y.total, y.draws, y.unknown]),
    [
      [2023, 411, 2, 0],
      [2024, 0, 0, 0],
      [2025, 0, 1, 1],
      [2026, 1200, 2, 0],
      [2027, 0, 0, 0],
    ],
  );
  assert.deepEqual(years[0].types, {
    employer: 400,
    graduate: 0,
    workforce: 0,
    entrepreneur: 11,
    other: 0,
  });
});

test("years end at the latest draw if it is dated after this year", () => {
  const years = yearlyInvitations([draw("2027-02-01", ["foreign-worker"])], NOW);
  assert.deepEqual(
    years.map((y) => y.year),
    [2027],
  );
  assert.deepEqual(yearlyInvitations([], NOW), []);
});

test("a stream's draws are listed newest first, with its cut-offs and other streams", () => {
  const draws = [
    draw("2026-12-01", ["workforce-priority"], 1069, [
      { stream: "workforce-priority", score: 89, group: "TEER 0–3" },
      { stream: "workforce-priority", score: 83, group: "TEER 4–5" },
    ], "Healthcare"),
    draw("2026-04-30", ["foreign-worker", "international-student"], 1063, [
      { stream: "foreign-worker", score: 57 },
      { stream: "international-student", score: 81 },
    ], "GTA"),
    draw("2024-10-08", ["foreign-worker"], 2, [], "Economic Mobility Pathways Project"),
  ];
  assert.deepEqual(streamDraws(draws, "workforce-priority"), [
    {
      date: "2026-12-01",
      title: "Healthcare",
      cutoffs: [{ score: 89, group: "TEER 0–3" }, { score: 83, group: "TEER 4–5" }],
      invitations: 1069,
      others: [],
    },
  ]);
  assert.deepEqual(streamDraws(draws, "foreign-worker"), [
    {
      date: "2026-04-30",
      title: "GTA",
      cutoffs: [{ score: 57, group: null }],
      invitations: 1063,
      others: ["international-student"],
    },
    {
      date: "2024-10-08",
      title: "Economic Mobility Pathways Project",
      cutoffs: [],
      invitations: 2,
      others: [],
    },
  ]);
  assert.deepEqual(streamDraws(draws, "phd-graduate"), []);
});

test("each draw day gives the stream's lowest score and invitations, shared ones apart", () => {
  const fw = (/** @type {number} */ score) => ({ stream: "foreign-worker", score });
  const draws = [
    draw("2026-03-25", ["foreign-worker"], 431, [fw(61)]),
    draw("2026-03-25", ["foreign-worker", "international-student"], 251, [
      fw(53),
      { stream: "international-student", score: 1 },
    ]),
    draw("2026-03-25", ["foreign-worker"], null, [fw(54)]),
    draw("2026-03-18", ["masters-graduate"], 1107, [{ stream: "masters-graduate", score: 30 }]),
    draw("2026-03-18", ["foreign-worker"], 97, [fw(36)]),
    draw("2025-06-03", ["foreign-worker", "in-demand-skills"], 334, []),
  ];
  assert.deepEqual(streamDays(draws, "foreign-worker"), [
    { date: "2025-06-03", lowest: null, highest: null, draws: 1, own: 0, shared: 334, unknown: 0 },
    { date: "2026-03-18", lowest: 36, highest: 36, draws: 1, own: 97, shared: 0, unknown: 0 },
    { date: "2026-03-25", lowest: 53, highest: 61, draws: 3, own: 431, shared: 251, unknown: 1 },
  ]);
  assert.deepEqual(streamDays(draws, "workforce-priority"), []);
});

test("the last 12 months rank the draw types by invitations, then name", () => {
  const draws = [
    draw("2026-12-01", ["workforce-priority"], 1798),
    draw("2026-04-22", ["masters-graduate", "phd-graduate"], 918),
    draw("2026-04-08", ["foreign-worker"], null),
    draw("2026-02-02", ["foreign-worker"], 1649),
    draw("2025-12-17", ["phd-graduate"], 99999),
  ];
  assert.deepEqual(recentTypes(draws, NOW), [
    { type: "workforce", label: "Ontario Workforce Priority", draws: 1, invitations: 1798, unknown: 0 },
    { type: "employer", label: "Employer Job Offer", draws: 2, invitations: 1649, unknown: 1 },
    { type: "graduate", label: "Masters and PhD Graduate", draws: 1, invitations: 918, unknown: 0 },
  ]);
  assert.deepEqual(recentTypes([], NOW), []);
});

test("totals say how many draws they leave out", () => {
  assert.equal(describeUnknown(0), "");
  assert.equal(
    describeUnknown(1),
    "The invitation totals leave out 1 draw whose announcement gave no number.",
  );
  assert.equal(
    describeUnknown(2),
    "The invitation totals leave out 2 draws whose announcements gave no number.",
  );
});
