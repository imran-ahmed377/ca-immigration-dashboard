/**
 * Figures for the "OINP insights" section (SPEC W9), worked out from the draws in
 * oinp_draws.json: this year against the same dates last year, the lowest score and the
 * invitations of one stream on each draw day, invitations per year by draw type, and the
 * last 12 months.
 *
 * Ontario gives one number of invitations per draw, even when a draw covers several
 * streams, so invitations are counted by draw type, never split between streams. A
 * stream's own figures keep the invitations of draws shared with other streams apart. A draw's type is the
 * family of its first stream: every draw so far has kept to one family. A draw whose
 * announcement gave no number (`invitations` is null) still counts as a draw, but adds
 * nothing to a total, and each total says how many draws it leaves out. Before 2025 each
 * stream's part of a draw is a draw of its own, as Ontario's invitations page lists them.
 *
 * Draw dates are calendar dates, compared as "YYYY-MM-DD" strings in UTC. These are pure
 * functions, tested in tests/js/oinp-insights.test.mjs.
 */

import { lastTwelveMonths, splitYearToDate, yearOf } from "./periods.js";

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
  { id: "entrepreneur", label: "Entrepreneur", streams: ["entrepreneur"] },
  { id: "other", label: "Other streams", streams: [] },
]);

/** The type of a draw whose first stream no type above lists. */
const FALLBACK_TYPE = "other";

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
 * @typedef {object} Year One year's draws, for the columns.
 * @property {number} year
 * @property {Object<string, number>} types Invitations by draw type id.
 * @property {number} total
 * @property {number} draws
 * @property {number} unknown How many of its draws gave no number.
 */

/**
 * @typedef {object} StreamDraw One draw that included a stream, for the trend's table.
 * @property {string} date "YYYY-MM-DD".
 * @property {string} title The draw's title.
 * @property {{score: number, group: string | null}[]} cutoffs The stream's cut-offs in
 *   the draw, in the announcement's order. A group is a part of the stream, such as
 *   "TEER 0–3".
 * @property {number | null} invitations The whole draw's, or null if it gave no number.
 * @property {string[]} others The draw's other streams, in its order.
 */

/**
 * @typedef {object} StreamDay One draw day of a stream, for the trend chart.
 * @property {string} date "YYYY-MM-DD".
 * @property {number | null} lowest The lowest score invited in the stream that day, or null
 *   when no cut-off was published.
 * @property {number | null} highest The highest of that day's cut-offs in the stream.
 * @property {number} draws How many of that day's draws included the stream.
 * @property {number} own Invitations of the draws that were for this stream only.
 * @property {number} shared Invitations of the draws that also covered other streams.
 * @property {number} unknown How many of the day's draws gave no number.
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
 * Total the invitations of each year, split by draw type. The years run without gaps from
 * the first draw's year to this year, so a year without draws shows as zero.
 * @param {OinpDraw[]} draws
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {Year[]} Oldest first; empty if there are no draws.
 */
export function yearlyInvitations(draws, now) {
  if (draws.length === 0) {
    return [];
  }
  const years = draws.map((d) => yearOf(d.date));
  const first = Math.min(...years);
  const last = Math.max(new Date(now).getUTCFullYear(), ...years);
  const totals = [];
  for (let year = first; year <= last; year += 1) {
    const types = Object.fromEntries(DRAW_TYPES.map((t) => [t.id, 0]));
    totals.push({ year, types, total: 0, draws: 0, unknown: 0 });
  }
  for (const draw of draws) {
    const entry = totals[yearOf(draw.date) - first];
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
 * List the draws that included a stream, newest first, as draws are stored.
 * @param {OinpDraw[]} draws Newest first.
 * @param {string} stream A stream ID.
 * @returns {StreamDraw[]}
 */
export function streamDraws(draws, stream) {
  return draws
    .filter((draw) => draw.streams.includes(stream))
    .map((draw) => ({
      date: draw.date,
      title: draw.title,
      cutoffs: draw.cutoffs
        .filter((cutoff) => cutoff.stream === stream)
        .map((cutoff) => ({ score: cutoff.score, group: cutoff.group ?? null })),
      invitations: draw.invitations,
      others: draw.streams.filter((other) => other !== stream),
    }));
}

/**
 * Work out a stream's draw days: the lowest score invited each day, and the invitations of
 * the day's draws. Same-day draws often aim at different jobs or regions, so the day's
 * lowest, with its highest and number of draws beside it, is one point on the line; the
 * table lists every draw. A draw that also covered other streams gave one number for all
 * of them, so its invitations are kept apart as shared.
 * @param {OinpDraw[]} draws Newest first.
 * @param {string} stream A stream ID.
 * @returns {StreamDay[]} Oldest first.
 */
export function streamDays(draws, stream) {
  const days = new Map();
  for (const draw of streamDraws(draws, stream)) {
    const day = days.get(draw.date) ?? newDay(draw.date);
    addToDay(day, draw);
    days.set(draw.date, day);
  }
  return [...days.values()].sort((a, b) => (a.date < b.date ? -1 : Number(a.date > b.date)));
}

/**
 * Start a draw day with no draws yet.
 * @param {string} date
 * @returns {StreamDay}
 */
function newDay(date) {
  return { date, lowest: null, highest: null, draws: 0, own: 0, shared: 0, unknown: 0 };
}

/**
 * Add one draw to its day: its cut-offs, and its invitations as the stream's own or shared.
 * @param {StreamDay} day Changed in place.
 * @param {StreamDraw} draw
 * @returns {void}
 */
function addToDay(day, draw) {
  day.draws += 1;
  for (const { score } of draw.cutoffs) {
    day.lowest = Math.min(day.lowest ?? score, score);
    day.highest = Math.max(day.highest ?? score, score);
  }
  if (draw.invitations === null) {
    day.unknown += 1;
  } else if (draw.others.length > 0) {
    day.shared += draw.invitations;
  } else {
    day.own += draw.invitations;
  }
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
