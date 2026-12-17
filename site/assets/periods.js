/**
 * The periods both insights sections compare (SPEC W7, W9): this year so far against the
 * same dates last year, the last 12 months, and the gaps between draw days. Works on any
 * draw with a calendar date, so the Express Entry and OINP pages share it.
 *
 * Draw dates are calendar dates, so every comparison here is between "YYYY-MM-DD"
 * strings in UTC. These are pure functions, tested in tests/js/periods.test.mjs.
 */

import { formatNumber, formatPercent } from "./format.js";

/** Milliseconds in one day. */
const MS_PER_DAY = 24 * 60 * 60 * 1000;

/** "Last 12 months" means the last this many days. */
export const RECENT_DAYS = 365;

/**
 * @typedef {object} Dated Anything with a calendar date, such as a draw.
 * @property {string} date "YYYY-MM-DD".
 */

/**
 * Split out the draws of this year so far, and those over the same dates last year.
 * @template {Dated} T
 * @param {T[]} draws
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {{year: number, current: T[], previous: T[]}}
 */
export function splitYearToDate(draws, now) {
  const today = isoDate(now);
  const year = yearOf(today);
  const sameDayLastYear = `${year - 1}${today.slice(4)}`;
  return {
    year,
    current: draws.filter((d) => yearOf(d.date) === year && d.date <= today),
    previous: draws.filter((d) => yearOf(d.date) === year - 1 && d.date <= sameDayLastYear),
  };
}

/**
 * Keep the draws of the last 12 months.
 * @template {Dated} T
 * @param {T[]} draws
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {T[]} In the order given.
 */
export function lastTwelveMonths(draws, now) {
  const since = isoDate(now - RECENT_DAYS * MS_PER_DAY);
  return draws.filter((d) => d.date > since);
}

/**
 * Find the most recent draw, and how many whole days ago it was.
 * @template {Dated} T
 * @param {T[]} draws Must not be empty.
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {{draw: T, days: number}} The first of the latest day's draws in the order
 *   given. Days is never negative, even for a draw dated tomorrow in UTC.
 */
export function latestDraw(draws, now) {
  const draw = draws.reduce((latest, d) => (d.date > latest.date ? d : latest));
  const days = Math.floor((Date.parse(isoDate(now)) - Date.parse(draw.date)) / MS_PER_DAY);
  return { draw, days: Math.max(0, days) };
}

/**
 * Work out the average number of days between draw days in the last 12 months. Several
 * draws on one day count as one draw day.
 * @param {Dated[]} draws
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {number | null} Null if there were fewer than two draw days.
 */
export function averageDaysBetweenDraws(draws, now) {
  const days = [...new Set(lastTwelveMonths(draws, now).map((d) => d.date))].sort();
  if (days.length < 2) {
    return null;
  }
  const span = Date.parse(days[days.length - 1]) - Date.parse(days[0]);
  return span / MS_PER_DAY / (days.length - 1);
}

/**
 * Describe a change in a total as a percentage, such as "Up 60% from the same period of 2025".
 * @param {number} current This year's total so far.
 * @param {number} previous The total over the same dates last year.
 * @param {number} previousYear
 * @returns {string}
 */
export function describePercent(current, previous, previousYear) {
  const period = `the same period of ${previousYear}`;
  if (previous === 0) {
    return `None in ${period}`;
  }
  const change = current / previous - 1;
  if (formatPercent(Math.abs(change)) === formatPercent(0)) {
    return `No change from ${period}`;
  }
  return `${change > 0 ? "Up" : "Down"} ${formatPercent(Math.abs(change))} from ${period}`;
}

/**
 * Describe a change in a count, such as "15 more than the same period of 2025".
 * @param {number} current This year's count so far.
 * @param {number} previous The count over the same dates last year.
 * @param {number} previousYear
 * @returns {string}
 */
export function describeCount(current, previous, previousYear) {
  const period = `the same period of ${previousYear}`;
  const change = current - previous;
  if (change === 0) {
    return `No change from ${period}`;
  }
  return `${formatNumber(Math.abs(change))} ${change > 0 ? "more" : "fewer"} than ${period}`;
}

/**
 * Return the same calendar date a number of years earlier or later, such as two years ago.
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @param {number} years How many years to move; negative goes back.
 * @returns {string} A "YYYY-MM-DD" date. February 29 becomes March 1 in other years.
 */
export function shiftYears(now, years) {
  const date = new Date(now);
  date.setUTCFullYear(date.getUTCFullYear() + years);
  return isoDate(date.getTime());
}

/**
 * Return a moment's calendar date in UTC.
 * @param {number} ms A time in milliseconds.
 * @returns {string} "YYYY-MM-DD".
 */
export function isoDate(ms) {
  return new Date(ms).toISOString().slice(0, "YYYY-MM-DD".length);
}

/**
 * Return the year of a "YYYY-MM-DD" date.
 * @param {string} date
 * @returns {number}
 */
export function yearOf(date) {
  return Number(date.slice(0, "YYYY".length));
}
