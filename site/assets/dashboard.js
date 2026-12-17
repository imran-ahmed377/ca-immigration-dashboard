/**
 * Fills the "Express Entry insights" section from the draws (SPEC W7): four headline
 * figures, the CRS cut-off trend with its program and period controls, invitations per
 * year, and the last 12 months by program.
 *
 * insights.js and periods.js work out the figures, charts.js draws the charts, and
 * insight-parts.js builds the tiles, bars and tables. Every chart has a visible
 * one-sentence summary and a "Show as table" twin with every value, so neither colour nor
 * the tooltip is ever the only way to read the data.
 */

import { drawColumnChart, drawLineChart, showChartMessage } from "./charts.js";
import { byId, element } from "./dom.js";
import { formatDecimal, formatNumber } from "./format.js";
import { barRow, dataTable, dateText, legendItem, tile } from "./insight-parts.js";
import {
  GROUPS,
  classify,
  cutoffSeries,
  recentPrograms,
  yearToDate,
  yearlyInvitations,
} from "./insights.js";
import {
  averageDaysBetweenDraws,
  describeCount,
  describePercent,
  latestDraw,
  shiftYears,
} from "./periods.js";

/** Ids of the elements this module fills. Each must exist in index.html. */
const IDS = Object.freeze({
  tiles: "stat-tiles",
  trendControls: "trend-controls",
  trendChart: "trend-chart",
  trendSummary: "trend-summary",
  trendTable: "trend-table",
  yearlyLegend: "yearly-legend",
  yearlyChart: "yearly-chart",
  yearlySummary: "yearly-summary",
  yearlyTable: "yearly-table",
  recentList: "recent-list",
});

/** The trend's period choices: how many years back, or null for every round since 2015. */
const PERIODS = Object.freeze({ "2y": 2, all: null });

/** What the trend chart plots. */
const VALUE_NAME = "CRS cut-off";

/** The draw fields shown in the trend's table, with their headings. */
const TREND_COLUMNS = ["Date", "Round", "Program", "Invitations", "CRS cut-off"];

/**
 * @typedef {import("./insights.js").Draw} Draw
 * @typedef {import("./insights.js").ProgramTotal} ProgramTotal
 */

/**
 * @typedef {object} TrendChoice
 * @property {string} group The program group to chart.
 * @property {number | null} years How many years back, or null for every round.
 */

/**
 * Fill the insights section. Its container must already be visible, so the charts can
 * measure their width.
 * @param {Draw[]} draws Valid draws, newest first. Must not be empty.
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {void}
 */
export function showInsights(draws, now) {
  renderTiles(draws, now);
  renderYearly(draws, now);
  renderRecent(draws, now);
  const form = byId(IDS.trendControls);
  const update = () => renderTrend(draws, now, trendChoice(form));
  form.addEventListener("input", update);
  // Enter would submit the form, which the CSP forbids (form-action 'none').
  form.addEventListener("submit", (event) => event.preventDefault());
  update();
}

/**
 * Show the four headline figures.
 * @param {Draw[]} draws
 * @param {number} now
 * @returns {void}
 */
function renderTiles(draws, now) {
  const { year, current, previous } = yearToDate(draws, now);
  const latest = latestDraw(draws, now);
  const latestDate = dateText(latest.draw.date);
  const tiles = [
    tile(`Invitations in ${year}`, formatNumber(current.invitations),
      describePercent(current.invitations, previous.invitations, year - 1)),
    tile(`Rounds in ${year}`, formatNumber(current.rounds),
      describeCount(current.rounds, previous.rounds, year - 1)),
    tile("Days since the last round", formatNumber(latest.days),
      `${latestDate} · ${classify(latest.draw.category).name}`),
  ];
  const gap = averageDaysBetweenDraws(draws, now);
  if (gap !== null) {
    tiles.push(tile("Average days between draws", formatDecimal(gap), "Over the last 12 months"));
  }
  byId(IDS.tiles).replaceChildren(...tiles);
}

/**
 * Read the trend's program and period from its form.
 * @param {HTMLElement} form
 * @returns {TrendChoice}
 */
function trendChoice(form) {
  const data = new FormData(/** @type {HTMLFormElement} */ (form));
  const group = String(data.get("program"));
  const period = String(data.get("period"));
  return {
    group: GROUPS.some((g) => g.id === group) ? group : GROUPS[1].id,
    years: Object.hasOwn(PERIODS, period) ? PERIODS[period] : PERIODS["2y"],
  };
}

/**
 * Draw the CRS cut-off trend for one program and period, with its summary and table.
 * @param {Draw[]} draws
 * @param {number} now
 * @param {TrendChoice} choice
 * @returns {void}
 */
function renderTrend(draws, now, choice) {
  const since = choice.years === null ? null : shiftYears(now, -choice.years);
  const series = cutoffSeries(draws, choice.group, since);
  const label = groupLabel(choice.group);
  const period = since === null ? "since the first round" : `since ${dateText(since)}`;
  const summary = byId(IDS.trendSummary);
  const chart = byId(IDS.trendChart);
  const table = byId(IDS.trendTable);
  // The "Show as table" control is pointless when there is nothing to tabulate.
  table.closest("details")?.toggleAttribute("hidden", series.length === 0);
  if (series.length === 0) {
    showChartMessage(chart, noRoundsMessage(draws, choice.group, label, period));
    summary.textContent = "";
    table.replaceChildren();
    return;
  }
  const chartLabel = `${VALUE_NAME}s of ${label} rounds ${period}`;
  const points = series.map(trendPoint);
  drawLineChart(chart, { label: chartLabel, group: choice.group, valueName: VALUE_NAME, points });
  summary.textContent = trendSummary(series, label, period);
  const rows = [...series].reverse().map(trendRow);
  table.replaceChildren(dataTable(`${label} rounds ${period}`, TREND_COLUMNS, rows));
}

/**
 * Explain an empty trend, and point to the rounds that do exist.
 * @param {Draw[]} draws
 * @param {string} group
 * @param {string} label The program's name.
 * @param {string} period Such as "since Dec 15, 2024".
 * @returns {string}
 */
function noRoundsMessage(draws, group, label, period) {
  const last = cutoffSeries(draws, group, null).at(-1);
  const message = `No ${label} rounds ${period}.`;
  if (last === undefined) {
    return message;
  }
  return `${message} The latest was on ${dateText(last.date)}. Choose “All years” to see them.`;
}

/**
 * Turn a draw into a row of the trend's table.
 * @param {Draw} draw
 * @returns {string[]}
 */
function trendRow(draw) {
  return [
    dateText(draw.date),
    draw.round,
    classify(draw.category).name,
    formatNumber(draw.invitations),
    formatNumber(draw.crs_cutoff),
  ];
}

/**
 * Turn a draw into a point on the trend line.
 * @param {Draw} draw
 * @returns {import("./charts.js").Point}
 */
function trendPoint(draw) {
  return {
    time: Date.parse(draw.date),
    value: draw.crs_cutoff,
    title: dateText(draw.date),
    note: `Round ${draw.round} · ${formatNumber(draw.invitations)} invitations`,
  };
}

/**
 * Summarize a trend in one sentence, for every reader and as the chart's text alternative.
 * @param {Draw[]} series Oldest first, not empty.
 * @param {string} label The program's name.
 * @param {string} period Such as "since Dec 15, 2024".
 * @returns {string}
 */
function trendSummary(series, label, period) {
  const values = series.map((d) => d.crs_cutoff);
  const last = series[series.length - 1];
  const rounds = series.length === 1 ? "1 round" : `${formatNumber(series.length)} rounds`;
  return (
    `${label}: ${rounds} ${period}, with cut-offs from ${formatNumber(Math.min(...values))} ` +
    `to ${formatNumber(Math.max(...values))}. The latest, on ${dateText(last.date)}, ` +
    `was ${formatNumber(last.crs_cutoff)}.`
  );
}

/**
 * Draw invitations per year, split by program group, with its legend, summary and table.
 * @param {Draw[]} draws
 * @param {number} now
 * @returns {void}
 */
function renderYearly(draws, now) {
  const years = yearlyInvitations(draws);
  const { year: thisYear } = yearToDate(draws, now);
  const title = (/** @type {number} */ year) =>
    year === thisYear ? `${year}, so far` : String(year);
  const columns = years.map((entry) => ({
    label: String(entry.year),
    title: title(entry.year),
    parts: GROUPS.map((g) => ({ group: g.id, name: g.label, value: entry.groups[g.id] })),
    total: entry.total,
  }));
  byId(IDS.yearlyLegend).replaceChildren(...GROUPS.map(legendItem));
  const first = years[0].year;
  const last = years[years.length - 1].year;
  const chartLabel = `Invitations per year from ${first} to ${last}, by program`;
  drawColumnChart(byId(IDS.yearlyChart), { label: chartLabel, columns });
  const total = years.reduce((sum, entry) => sum + entry.total, 0);
  const peak = years.reduce((best, entry) => (entry.total > best.total ? entry : best));
  byId(IDS.yearlySummary).textContent =
    `${formatNumber(total)} invitations from ${first} to ${last}. ` +
    `The most were in ${title(peak.year)}: ${formatNumber(peak.total)}.`;
  const headings = ["Year", ...GROUPS.map((g) => g.label), "Total"];
  const rows = [...years].reverse().map((entry) => [
    title(entry.year),
    ...GROUPS.map((g) => formatNumber(entry.groups[g.id])),
    formatNumber(entry.total),
  ]);
  const table = dataTable("Invitations per year, by program", headings, rows);
  byId(IDS.yearlyTable).replaceChildren(table);
}

/**
 * List the last 12 months by program, largest number of invitations first, each with a bar.
 * @param {Draw[]} draws
 * @param {number} now
 * @returns {void}
 */
function renderRecent(draws, now) {
  const programs = recentPrograms(draws, now);
  const list = byId(IDS.recentList);
  if (programs.length === 0) {
    list.replaceChildren(element("li", "state", "No rounds in the last 12 months."));
    return;
  }
  const most = programs[0].invitations;
  list.replaceChildren(...programs.map((program) => barRow(recentBar(program), most)));
}

/**
 * Describe one program's row in the 12-month list.
 * @param {ProgramTotal} program
 * @returns {import("./insight-parts.js").Bar}
 */
function recentBar(program) {
  const rounds = program.rounds === 1 ? "1 round" : `${formatNumber(program.rounds)} rounds`;
  const { name, invitations, group } = program;
  return { name, note: rounds, invitations, group };
}

/**
 * Return a group's display name.
 * @param {string} group A group id from GROUPS.
 * @returns {string}
 */
function groupLabel(group) {
  return GROUPS.find((g) => g.id === group)?.label ?? group;
}
