/**
 * Figures for the "Express Entry insights" section (SPEC W7), worked out from the draws in
 * draws.json: totals per year, this year against the same dates last year, the CRS
 * cut-offs of one program over time, and the last 12 months by program.
 *
 * IRCC names each round's program in free text, and the names change between versions,
 * such as "French language proficiency (Version 1)" and "French-Language proficiency
 * 2026-Version 2". classify() turns a name into a stable display name and one of five
 * program groups. A name it doesn't recognize goes into "Other targeted rounds", so a new
 * IRCC category can never break the page.
 *
 * Draw dates are calendar dates, so every comparison here is between "YYYY-MM-DD"
 * strings in UTC. These are pure functions, tested in tests/js/insights.test.mjs.
 */

import { formatNumber, formatPercent } from "./format.js";

/** Milliseconds in one day. */
const MS_PER_DAY = 24 * 60 * 60 * 1000;

/** "Last 12 months" means the last this many days. */
export const RECENT_DAYS = 365;

/**
 * The program groups, in the order their colours are assigned and their parts are
 * stacked. The colour order is the one that passed the colour-blindness check, so keep
 * it; to add a group, check the palette again (docs/ARCHITECTURE.md, D19).
 */
export const GROUPS = Object.freeze([
  { id: "general", label: "General (all programs)", short: "General" },
  { id: "cec", label: "Canadian Experience Class", short: "CEC" },
  { id: "pnp", label: "Provincial Nominee Program", short: "PNP" },
  { id: "targeted", label: "Other targeted rounds", short: "Other" },
  { id: "french", label: "French-language proficiency", short: "French" },
]);

/** The group for any program name that no rule below matches. */
const FALLBACK_GROUP = "targeted";

/**
 * Known program names, matched in order, with the name shown for each. Earlier rules win,
 * so "Federal Skilled Trades" is matched before the general "trades" rule.
 */
const CATEGORY_RULES = Object.freeze([
  { pattern: /no program specified|^general$/i, name: "General (all programs)", group: "general" },
  { pattern: /canadian experience class/i, name: "Canadian Experience Class", group: "cec" },
  { pattern: /provincial nominee/i, name: "Provincial Nominee Program", group: "pnp" },
  { pattern: /french/i, name: "French-language proficiency", group: "french" },
  { pattern: /federal skilled trades/i, name: "Federal Skilled Trades", group: "targeted" },
  { pattern: /federal skilled worker/i, name: "Federal Skilled Worker", group: "targeted" },
  { pattern: /healthcare/i, name: "Healthcare and social services", group: "targeted" },
  { pattern: /physician/i, name: "Physicians with Canadian work experience", group: "targeted" },
  {
    pattern: /senior manager/i,
    name: "Senior managers with Canadian work experience",
    group: "targeted",
  },
  { pattern: /\bstem\b/i, name: "STEM occupations", group: "targeted" },
  { pattern: /\btrades?\b/i, name: "Trade occupations", group: "targeted" },
  { pattern: /transport/i, name: "Transport occupations", group: "targeted" },
  { pattern: /agricultur/i, name: "Agriculture and agri-food occupations", group: "targeted" },
  { pattern: /education/i, name: "Education occupations", group: "targeted" },
  { pattern: /military/i, name: "Skilled military recruits", group: "targeted" },
]);

/** Version labels IRCC adds to a category's name, such as "(Version 2)" or ", 2026-Version 1". */
const VERSION_LABELS = [/\s*\(version \d+\)/gi, /,?\s*\d{4}-version \d+/gi];

/**
 * @typedef {object} Group A program group: one chart colour and one stack in the columns.
 * @property {string} id
 * @property {string} label
 * @property {string} short
 */

/**
 * @typedef {object} ProgramTotal One program's rounds and invitations over a period.
 * @property {string} name
 * @property {string} group A group id from GROUPS.
 * @property {number} rounds
 * @property {number} invitations
 */

/**
 * @typedef {object} Draw
 * @property {string} round
 * @property {string} date A calendar date, "YYYY-MM-DD".
 * @property {string} category
 * @property {number} invitations
 * @property {number} crs_cutoff
 */

/**
 * Give a program name from the data its display name and group.
 * @param {string} category The draw's category, as IRCC wrote it.
 * @returns {{name: string, group: string}}
 */
export function classify(category) {
  const rule = CATEGORY_RULES.find((candidate) => candidate.pattern.test(category));
  if (rule !== undefined) {
    return { name: rule.name, group: rule.group };
  }
  const name = VERSION_LABELS.reduce((text, label) => text.replace(label, ""), category).trim();
  return { name: name === "" ? category : name, group: FALLBACK_GROUP };
}

/**
 * Total the invitations of each year, split by group. Years without rounds are included
 * as zeros, so the years run without gaps from the first round to the last.
 * @param {Draw[]} draws
 * @returns {{year: number, total: number, groups: Object<string, number>}[]} Oldest first.
 */
export function yearlyInvitations(draws) {
  if (draws.length === 0) {
    return [];
  }
  const years = draws.map((draw) => yearOf(draw.date));
  const first = Math.min(...years);
  const last = Math.max(...years);
  const totals = [];
  for (let year = first; year <= last; year += 1) {
    totals.push({ year, total: 0, groups: Object.fromEntries(GROUPS.map((g) => [g.id, 0])) });
  }
  for (const draw of draws) {
    const entry = totals[yearOf(draw.date) - first];
    entry.total += draw.invitations;
    entry.groups[classify(draw.category).group] += draw.invitations;
  }
  return totals;
}

/**
 * Count rounds and invitations so far this year, and over the same dates last year.
 * @param {Draw[]} draws
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {{year: number, current: Tally, previous: Tally}}
 */
export function yearToDate(draws, now) {
  const today = isoDate(now);
  const year = yearOf(today);
  const sameDayLastYear = `${year - 1}${today.slice(4)}`;
  return {
    year,
    current: tally(draws.filter((d) => yearOf(d.date) === year && d.date <= today)),
    previous: tally(draws.filter((d) => yearOf(d.date) === year - 1 && d.date <= sameDayLastYear)),
  };
}

/**
 * @typedef {object} Tally
 * @property {number} rounds
 * @property {number} invitations
 */

/**
 * Count rounds and add up their invitations.
 * @param {Draw[]} draws
 * @returns {Tally}
 */
function tally(draws) {
  return {
    rounds: draws.length,
    invitations: draws.reduce((sum, draw) => sum + draw.invitations, 0),
  };
}

/**
 * Find the most recent round, and how many whole days ago it was.
 * @param {Draw[]} draws Must not be empty.
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {{draw: Draw, days: number}} Days is never negative, even for a round dated
 *   tomorrow in UTC.
 */
export function latestRound(draws, now) {
  const draw = draws.reduce((latest, d) => (d.date > latest.date ? d : latest));
  const days = Math.floor((Date.parse(isoDate(now)) - Date.parse(draw.date)) / MS_PER_DAY);
  return { draw, days: Math.max(0, days) };
}

/**
 * Work out the average number of days between draw days in the last 12 months. Several
 * rounds on one day count as one draw day.
 * @param {Draw[]} draws
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {number | null} Null if there were fewer than two draw days.
 */
export function averageDaysBetweenDraws(draws, now) {
  const since = isoDate(now - RECENT_DAYS * MS_PER_DAY);
  const days = [...new Set(draws.filter((d) => d.date > since).map((d) => d.date))].sort();
  if (days.length < 2) {
    return null;
  }
  const span = Date.parse(days[days.length - 1]) - Date.parse(days[0]);
  return span / MS_PER_DAY / (days.length - 1);
}

/**
 * List one group's rounds in date order, for the CRS cut-off trend.
 * @param {Draw[]} draws Newest first, as draws.json stores them.
 * @param {string} group A group id from GROUPS.
 * @param {string | null} since Only rounds on or after this "YYYY-MM-DD" date, or null for all.
 * @returns {Draw[]} Oldest first. Rounds on the same day keep their round order.
 */
export function cutoffSeries(draws, group, since) {
  return draws
    .filter((d) => classify(d.category).group === group && (since === null || d.date >= since))
    .reverse()
    .sort((a, b) => (a.date < b.date ? -1 : Number(a.date > b.date)));
}

/**
 * Total the last 12 months by program, largest number of invitations first.
 * @param {Draw[]} draws
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {ProgramTotal[]}
 */
export function recentPrograms(draws, now) {
  const since = isoDate(now - RECENT_DAYS * MS_PER_DAY);
  const programs = new Map();
  for (const draw of draws.filter((d) => d.date > since)) {
    const { name, group } = classify(draw.category);
    const entry = programs.get(name) ?? { name, group, rounds: 0, invitations: 0 };
    entry.rounds += 1;
    entry.invitations += draw.invitations;
    programs.set(name, entry);
  }
  return [...programs.values()].sort(
    (a, b) => b.invitations - a.invitations || a.name.localeCompare(b.name),
  );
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
function yearOf(date) {
  return Number(date.slice(0, "YYYY".length));
}
