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
 * The periods compared, such as the last 12 months, are in periods.js, which the OINP page
 * shares. These are pure functions, tested in tests/js/insights.test.mjs.
 */

import { lastTwelveMonths, splitYearToDate, yearOf } from "./periods.js";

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
  const { year, current, previous } = splitYearToDate(draws, now);
  return { year, current: tally(current), previous: tally(previous) };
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
  const programs = new Map();
  for (const draw of lastTwelveMonths(draws, now)) {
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
