/**
 * Figures for the "OINP insights" section (SPEC W9), worked out from the draws in
 * oinp_draws.json: this year against the same dates last year, the lowest score of one
 * stream on each draw day, invitations per month by draw type, and the last 12 months.
 *
 * Ontario gives one number of invitations per draw, even when a draw covers several
 * streams, so invitations are counted by draw type, never by stream. A draw's type is the
 * family of its first stream: every draw so far has kept to one family. A draw whose
 * announcement gave no number (`invitations` is null) still counts as a draw, but adds
 * nothing to a total, and each total says how many draws it leaves out.
 *
 * Draw dates are calendar dates, compared as "YYYY-MM-DD" strings in UTC. These are pure
 * functions, tested in tests/js/oinp-insights.test.mjs.
 */

import { lastTwelveMonths, splitYearToDate } from "./periods.js";

/**
 * The draw types, in the order their colours are assigned and their parts are stacked. The
 * colour order is the one that passed the colour-blindness check, so keep it; to add a
 * type, check the palette again (docs/ARCHITECTURE.md, D19).
 */
export const DRAW_TYPES = Object.freeze([
  {
    id: "employer",
    label: "Employer Job Offer",
    streams: ["foreign-worker", "international-student", "in-demand-skills"],
  },
  {
    id: "graduate",
    label: "Masters and PhD Graduate",
    streams: ["masters-graduate", "phd-graduate"],
  },
  { id: "workforce", label: "Ontario Workforce Priority", streams: ["workforce-priority"] },
  { id: "other", label: "Other streams", streams: [] },
]);

/** The type of a draw whose first stream no type above lists. */
const FALLBACK_TYPE = "other";

/** Characters in a year, and in a "YYYY-MM" month. */
const YEAR_LENGTH = "YYYY".length;
const MONTH_LENGTH = "YYYY-MM".length;

/** Months in a year. */
const MONTHS_PER_YEAR = 12;

/**
 * @typedef {object} DrawType One chart colour and one stack in the columns.
 * @property {string} id
 * @property {string} label
 * @property {string[]} streams The stream IDs of the family.
 */

/**
 * @typedef {object} OinpDraw A draw that passed isOinpDraw (oinp-data.js).
 * @property {string} id
 * @property {string} date "YYYY-MM-DD".
 * @property {string} title
 * @property {number | null} invitations Null when the announcement gave no number.
 * @property {string[]} streams
 * @property {{stream: string, score: number, group?: string}[]} cutoffs
 */

/**
 * @typedef {object} Tally Draws and the invitations they gave.
 * @property {number} draws Every draw, with or without a number.
 * @property {number} invitations The sum of the numbers given.
 * @property {number} unknown How many draws gave no number.
 */

/**
 * @typedef {object} Month One month's draws, for the columns.
 * @property {string} month "YYYY-MM".
 * @property {Object<string, number>} types Invitations by draw type id.
 * @property {number} total
 * @property {number} draws
 * @property {number} unknown How many of its draws gave no number.
 */

/**
 * @typedef {object} CutoffDay One draw day of a stream's lowest scores, for the line.
 * @property {string} date "YYYY-MM-DD".
 * @property {number} lowest The lowest score invited in the stream that day.
 * @property {number} highest The highest of that day's cut-offs in the stream.
 * @property {number} draws How many of that day's draws gave the stream a cut-off.
 */

/**
 * @typedef {object} StreamCutoff One cut-off of a stream, for the trend's table.
 * @property {string} date "YYYY-MM-DD".
 * @property {string} title The draw's title.
 * @property {string | null} group The part of the stream, such as "TEER 0–3", if any.
 * @property {number} score
 */

/**
 * @typedef {object} TypeTotal One draw type's draws over a period.
 * @property {string} type A type id from DRAW_TYPES.
 * @property {string} label
 * @property {number} draws
 * @property {number} invitations
 * @property {number} unknown
 */

/**
 * Return a draw's type: the family of its first stream.
 * @param {OinpDraw} draw
 * @returns {string} A type id from DRAW_TYPES.
 */
export function drawType(draw) {
  return streamType(draw.streams[0]);
}

/**
 * Return the draw type a stream belongs to, which also gives the stream its colour.
 * @param {string} stream A stream ID.
 * @returns {string} A type id from DRAW_TYPES.
 */
export function streamType(stream) {
  const type = DRAW_TYPES.find((t) => t.streams.includes(stream));
  return type === undefined ? FALLBACK_TYPE : type.id;
}

/**
 * Return a draw type's name.
 * @param {string} type A type id from DRAW_TYPES.
 * @returns {string}
 */
export function typeLabel(type) {
  return DRAW_TYPES.find((t) => t.id === type)?.label ?? type;
}

/**
 * List the draw types that some draw has, in their colour order, so a legend or table
 * never names a type with no draws.
 * @param {OinpDraw[]} draws
 * @returns {DrawType[]}
 */
export function typesIn(draws) {
  const present = new Set(draws.map(drawType));
  return DRAW_TYPES.filter((t) => present.has(t.id));
}

/**
 * Count draws and add up the invitations they gave.
 * @param {OinpDraw[]} draws
 * @returns {Tally}
 */
export function tally(draws) {
  const known = draws.filter((d) => d.invitations !== null);
  return {
    draws: draws.length,
    invitations: known.reduce((sum, d) => sum + Number(d.invitations), 0),
    unknown: draws.length - known.length,
  };
}

/**
 * Count draws and invitations so far this year, and over the same dates last year.
 * @param {OinpDraw[]} draws
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {{year: number, current: Tally, previous: Tally}}
 */
export function oinpYearToDate(draws, now) {
  const { year, current, previous } = splitYearToDate(draws, now);
  return { year, current: tally(current), previous: tally(previous) };
}

/**
 * Total the invitations of each month, split by draw type. The months run without gaps
 * from the first draw's month to this month, so a month without draws shows as zero.
 * @param {OinpDraw[]} draws
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {Month[]} Oldest first; empty if there are no draws.
 */
export function monthlyInvitations(draws, now) {
  if (draws.length === 0) {
    return [];
  }
  const indexes = draws.map((d) => monthIndex(d.date));
  const first = Math.min(...indexes);
  const last = Math.max(monthIndex(new Date(now).toISOString()), ...indexes);
  const totals = [];
  for (let i = first; i <= last; i += 1) {
    const types = Object.fromEntries(DRAW_TYPES.map((t) => [t.id, 0]));
    totals.push({ month: monthName(i), types, total: 0, draws: 0, unknown: 0 });
  }
  for (const draw of draws) {
    const entry = totals[monthIndex(draw.date) - first];
    entry.draws += 1;
    if (draw.invitations === null) {
      entry.unknown += 1;
    } else {
      entry.types[drawType(draw)] += draw.invitations;
      entry.total += draw.invitations;
    }
  }
  return totals;
}

/**
 * Number a date's month from year 0, so months can be counted across years.
 * @param {string} date A date that starts "YYYY-MM", such as "2026-04-30".
 * @returns {number}
 */
function monthIndex(date) {
  const year = Number(date.slice(0, YEAR_LENGTH));
  const month = Number(date.slice(YEAR_LENGTH + 1, MONTH_LENGTH));
  return year * MONTHS_PER_YEAR + month - 1;
}

/**
 * Write a month numbered by monthIndex() as "YYYY-MM".
 * @param {number} index
 * @returns {string}
 */
function monthName(index) {
  const month = String((index % MONTHS_PER_YEAR) + 1).padStart(2, "0");
  return `${Math.floor(index / MONTHS_PER_YEAR)}-${month}`;
}

/**
 * List one stream's cut-offs, newest first, as draws are stored.
 * @param {OinpDraw[]} draws Newest first.
 * @param {string} stream A stream ID.
 * @returns {StreamCutoff[]} Each cut-off of the stream, in its draw's order.
 */
export function streamCutoffs(draws, stream) {
  return draws.flatMap((draw) =>
    draw.cutoffs
      .filter((cutoff) => cutoff.stream === stream)
      .map((cutoff) => ({
        date: draw.date,
        title: draw.title,
        group: cutoff.group ?? null,
        score: cutoff.score,
      })),
  );
}

/**
 * Work out a stream's lowest score on each draw day. Same-day draws often aim at different
 * jobs or regions, so the day's lowest, with its highest and number of draws beside it, is
 * one point on the line; the table lists every cut-off.
 * @param {OinpDraw[]} draws Newest first.
 * @param {string} stream A stream ID.
 * @returns {CutoffDay[]} Oldest first.
 */
export function cutoffDays(draws, stream) {
  const days = new Map();
  for (const draw of draws) {
    const scores = draw.cutoffs.filter((c) => c.stream === stream).map((c) => c.score);
    if (scores.length === 0) {
      continue;
    }
    const day = days.get(draw.date) ?? newDay(draw.date);
    day.lowest = Math.min(day.lowest, ...scores);
    day.highest = Math.max(day.highest, ...scores);
    day.draws += 1;
    days.set(draw.date, day);
  }
  return [...days.values()].sort((a, b) => (a.date < b.date ? -1 : Number(a.date > b.date)));
}

/**
 * Start a draw day with no cut-offs yet.
 * @param {string} date
 * @returns {CutoffDay}
 */
function newDay(date) {
  return { date, lowest: Infinity, highest: -Infinity, draws: 0 };
}

/**
 * Total the last 12 months by draw type, largest number of invitations first.
 * @param {OinpDraw[]} draws
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {TypeTotal[]} Only the types that had draws.
 */
export function recentTypes(draws, now) {
  const recent = lastTwelveMonths(draws, now);
  const totals = typesIn(recent).map((t) => {
    const ofType = recent.filter((d) => drawType(d) === t.id);
    return { type: t.id, label: t.label, ...tally(ofType) };
  });
  return totals.sort((a, b) => b.invitations - a.invitations || a.label.localeCompare(b.label));
}

/**
 * Say how many draws the invitation totals leave out because no number was published.
 * @param {number} unknown
 * @returns {string} Empty when there are none.
 */
export function describeUnknown(unknown) {
  if (unknown === 0) {
    return "";
  }
  const draws =
    unknown === 1 ? "1 draw whose announcement" : `${unknown} draws whose announcements`;
  return `The invitation totals leave out ${draws} gave no number.`;
}
