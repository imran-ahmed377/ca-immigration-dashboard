/**
 * Unit tests for site/assets/oinp-data.js, run by Node's built-in test runner.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  STREAMS,
  cutoffLines,
  isOinpDraw,
  pageUrl,
  streamName,
} from "../../site/assets/oinp-data.js";

/** A draw as oinp_draws.json stores it (SPEC §5.5), with some fields changed. */
function draw(changes = {}) {
  return {
    id: "2026-04-23-employer-job-offer-streams-candidates-invited-in-eastern-ontario",
    date: "2026-04-23",
    title: "Employer Job Offer streams: candidates invited in Eastern Ontario",
    url: "https://www.ontario.ca/page/2026-ontario-immigrant-nominee-program-updates#april23-0",
    invitations: 539,
    streams: ["foreign-worker", "international-student", "in-demand-skills"],
    cutoffs: [
      { stream: "foreign-worker", score: 63 },
      { stream: "international-student", score: 87 },
    ],
    ...changes,
  };
}

test("every stream in SPEC §5.5 has a name", () => {
  assert.deepEqual(Object.keys(STREAMS), [
    "foreign-worker",
    "international-student",
    "in-demand-skills",
    "masters-graduate",
    "phd-graduate",
    "workforce-priority",
    "entrepreneur",
  ]);
  assert.equal(streamName("in-demand-skills"), "In-Demand Skills");
});

test("an unknown stream is shown by its ID", () => {
  assert.equal(streamName("new-stream"), "new-stream");
  assert.equal(streamName("toString"), "toString");
});

test("cut-offs come first, then each stream without one", () => {
  assert.deepEqual(cutoffLines(draw()), [
    { stream: "Foreign Worker", group: null, score: 63 },
    { stream: "International Student", group: null, score: 87 },
    { stream: "In-Demand Skills", group: null, score: null },
  ]);
});

test("a stream with a cut-off per group shows each group", () => {
  const workforce = draw({
    streams: ["workforce-priority"],
    cutoffs: [
      { stream: "workforce-priority", score: 89, group: "TEER 0–3" },
      { stream: "workforce-priority", score: 83, group: "TEER 4–5" },
    ],
  });
  assert.deepEqual(cutoffLines(workforce), [
    { stream: "Workforce Priority", group: "TEER 0–3", score: 89 },
    { stream: "Workforce Priority", group: "TEER 4–5", score: 83 },
  ]);
});

test("a draw without scores lists every stream as not published", () => {
  const lines = cutoffLines(draw({ cutoffs: [] }));
  assert.deepEqual(
    lines.map((line) => [line.stream, line.score]),
    [
      ["Foreign Worker", null],
      ["International Student", null],
      ["In-Demand Skills", null],
    ],
  );
});

test("the updates page is the draw's link without its section", () => {
  assert.equal(
    pageUrl(draw().url),
    "https://www.ontario.ca/page/2026-ontario-immigrant-nominee-program-updates",
  );
  assert.equal(pageUrl("https://example.com/page"), "https://example.com/page");
});

test("a complete draw is shown, with or without a number or scores", () => {
  assert.equal(isOinpDraw(draw()), true);
  assert.equal(isOinpDraw(draw({ invitations: null, cutoffs: [] })), true);
  assert.equal(isOinpDraw(draw({ cutoffs: [{ stream: "x", score: 1, group: "TEER 0–3" }] })), true);
});

test("a draw with a missing or wrongly typed field is skipped", () => {
  const broken = [
    null,
    [],
    draw({ id: "" }),
    draw({ date: "23 April 2026" }),
    draw({ title: 7 }),
    draw({ invitations: "539" }),
    draw({ invitations: -1 }),
    draw({ streams: [] }),
    draw({ streams: [""] }),
    draw({ cutoffs: "none" }),
    draw({ cutoffs: [{ stream: "foreign-worker", score: "63" }] }),
    draw({ cutoffs: [{ stream: "foreign-worker", score: 63, group: "" }] }),
    draw({ cutoffs: [null] }),
  ];
  for (const value of broken) {
    assert.equal(isOinpDraw(value), false, JSON.stringify(value));
  }
});
