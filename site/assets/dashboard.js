/**
 * Fills the "Express Entry insights" section from the draws (SPEC W7): four headline
 * figures, the CRS cut-off trend with its program and period controls, invitations per
 * year, and the last 12 months by program.
 *
 * insights.js works out the figures and charts.js draws the charts. Every chart has a
 * visible one-sentence summary and a "Show as table" twin with every value, so neither
 * colour nor the tooltip is ever the only way to read the data.
 */

import { drawColumnChart, drawLineChart, showChartMessage } from "./charts.js";
import { byId, element } from "./dom.js";
import {
  formatCalendarDate,
  formatDecimal,
  formatNumber,
  parseCalendarDate,
} from "./format.js";
import {
  GROUPS,
  averageDaysBetweenDraws,
  classify,
  cutoffSeries,
  describeCount,
  describePercent,
  latestRound,
  recentPrograms,
  shiftYears,
  yearToDate,
  yearlyInvitations,
} from "./insights.js";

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

/** Text that is a formatted whole number, such as "3,000", in a table cell. */
const NUMBER_TEXT = /^\d[\d,]*$/;

/** The draw fields shown in the trend's table, with their headings. */
const TREND_COLUMNS = ["Date", "Round", "Program", "Invitations", "CRS cut-off"];

/**
 * @typedef {import("./insights.js").Draw} Draw
 * @typedef {import("./insights.js").Group} Group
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
  const latest = latestRound(draws, now);
  const latestDate = formatCalendarDate(parseCalendarDate(latest.draw.date));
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
 * Build one headline figure: a label, a large value, and a line of detail.
 * @param {string} label
 * @param {string} value
 * @param {string} detail
 * @returns {HTMLLIElement}
 */
function tile(label, value, detail) {
  const item = element("li", "card");
  item.append(
    element("p", "stat-label", label),
    element("p", "stat-value", value),
    element("p", "stat-detail", detail),
  );
  return item;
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
 * Build one legend entry: a colour swatch beside the group's name, in text colour.
 * @param {Group} group
 * @returns {HTMLLIElement}
 */
function legendItem(group) {
  const item = element("li");
  const swatch = element("span", `legend-swatch group-${group.id}`);
  swatch.setAttribute("aria-hidden", "true");
  item.append(swatch, group.label);
  return item;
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
  list.replaceChildren(...programs.map((program) => recentRow(program, most)));
}

/**
 * Build one row of the 12-month list: the program and its rounds, its invitations, and a bar.
 * @param {ProgramTotal} program
 * @param {number} most The largest number of invitations in the list, which fills a bar.
 * @returns {HTMLLIElement}
 */
function recentRow(program, most) {
  const rounds = program.rounds === 1 ? "1 round" : `${formatNumber(program.rounds)} rounds`;
  const name = element("span", "bar-name", program.name);
  name.append(element("span", "bar-note", ` · ${rounds}`));
  const value = element("span", "bar-value", formatNumber(program.invitations));
  value.append(element("span", "visually-hidden", " invitations"));
  const fill = element("span", `bar-fill group-${program.group}`);
  // CSSOM sizing: the CSP blocks style attributes in markup, but not this.
  fill.style.width = `${most === 0 ? 0 : (program.invitations / most) * 100}%`;
  const track = element("span", "bar-track");
  track.setAttribute("aria-hidden", "true");
  track.append(fill);
  const row = element("li", "bar-row");
  row.append(name, value, track);
  return row;
}

/**
 * Build a data table, the accessible twin of a chart.
 * @param {string} caption
 * @param {string[]} headings The first column's cells become row headers.
 * @param {string[][]} rows Text for each cell, in heading order.
 * @returns {HTMLTableElement}
 */
function dataTable(caption, headings, rows) {
  // A column of numbers is right-aligned, heading included, so its digits line up.
  const numeric = headings.map(
    (_, i) => i > 0 && rows.every((row) => NUMBER_TEXT.test(row[i])),
  );
  const headRow = element("tr");
  headings.forEach((heading, i) => {
    const th = element("th", numeric[i] ? "numeric" : undefined, heading);
    th.setAttribute("scope", "col");
    headRow.append(th);
  });
  const head = element("thead");
  head.append(headRow);
  const body = element("tbody");
  body.append(...rows.map((cells) => tableRow(cells, numeric)));
  const table = element("table");
  table.append(element("caption", undefined, caption), head, body);
  return table;
}

/**
 * Build one table row. The first cell labels the row.
 * @param {string[]} cells
 * @param {boolean[]} numeric Which columns hold numbers.
 * @returns {HTMLTableRowElement}
 */
function tableRow(cells, numeric) {
  const row = element("tr");
  cells.forEach((text, i) => {
    const className = numeric[i] ? "numeric" : undefined;
    const cell = element(i === 0 ? "th" : "td", className, text);
    if (i === 0) {
      cell.setAttribute("scope", "row");
    }
    row.append(cell);
  });
  return row;
}

/**
 * Return a group's display name.
 * @param {string} group A group id from GROUPS.
 * @returns {string}
 */
function groupLabel(group) {
  return GROUPS.find((g) => g.id === group)?.label ?? group;
}

/**
 * Format a "YYYY-MM-DD" date for reading, such as "Dec 15, 2024".
 * @param {string} date
 * @returns {string}
 */
function dateText(date) {
  return formatCalendarDate(parseCalendarDate(date));
}
