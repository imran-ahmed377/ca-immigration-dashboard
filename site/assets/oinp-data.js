/**
 * What the OINP page needs to know about oinp_draws.json (SPEC §5.5, W8): the name of each
 * stream, which draws are complete enough to show, and the lines of a draw's cut-off column.
 *
 * These are pure functions, tested in tests/js/oinp-data.test.mjs.
 */

import { isCount, isRecord, isText } from "./data.js";
import { parseCalendarDate } from "./format.js";

/** How each stream ID in the data is shown. An unknown ID is shown as it is. */
export const STREAMS = Object.freeze({
  "foreign-worker": "Foreign Worker",
  "international-student": "International Student",
  "in-demand-skills": "In-Demand Skills",
  "masters-graduate": "Masters Graduate",
  "phd-graduate": "PhD Graduate",
  "workforce-priority": "Workforce Priority",
  "entrepreneur": "Entrepreneur",
});

/**
 * @typedef {object} CutoffLine
 * @property {string} stream The stream's name.
 * @property {string | null} group The part of the stream, such as "TEER 0–3", if any.
 * @property {number | null} score The lowest score invited, or null if none was published.
 */

/**
 * Return a stream's name.
 * @param {string} id A stream ID from the data.
 * @returns {string}
 */
export function streamName(id) {
  return Object.hasOwn(STREAMS, id) ? STREAMS[id] : id;
}

/**
 * List the lines of a draw's cut-off column: each published cut-off in the announcement's
 * order, then each stream of the draw that has none, so every stream shows.
 * @param {object} draw A draw that passed isOinpDraw, with its `streams` and `cutoffs`.
 * @returns {CutoffLine[]}
 */
export function cutoffLines(draw) {
  const lines = draw.cutoffs.map((cutoff) => ({
    stream: streamName(cutoff.stream),
    group: cutoff.group ?? null,
    score: cutoff.score,
  }));
  const scored = new Set(draw.cutoffs.map((cutoff) => cutoff.stream));
  for (const stream of draw.streams) {
    if (!scored.has(stream)) {
      lines.push({ stream: streamName(stream), group: null, score: null });
    }
  }
  return lines;
}

/**
 * Return the yearly updates page a draw links to, without the section it points at.
 * @param {string} url A draw's URL, already checked to be a web address.
 * @returns {string}
 */
export function pageUrl(url) {
  return url.split("#", 1)[0];
}

/**
 * Check that a draw has every field the table shows. The URL is checked when linked.
 * @param {unknown} draw
 * @returns {boolean}
 */
export function isOinpDraw(draw) {
  return (
    isRecord(draw) &&
    isText(draw.id) &&
    parseCalendarDate(draw.date) !== null &&
    isText(draw.title) &&
    (draw.invitations === null || isCount(draw.invitations)) &&
    Array.isArray(draw.streams) &&
    draw.streams.length > 0 &&
    draw.streams.every(isText) &&
    Array.isArray(draw.cutoffs) &&
    draw.cutoffs.every(isCutoff)
  );
}

/**
 * Check that a cut-off has a stream, a score, and, if any, a group.
 * @param {unknown} cutoff
 * @returns {boolean}
 */
function isCutoff(cutoff) {
  return (
    isRecord(cutoff) &&
    isText(cutoff.stream) &&
    isCount(cutoff.score) &&
    (cutoff.group === undefined || isText(cutoff.group))
  );
}
