/**
 * Fills the "OINP insights" section from the OINP draws (SPEC W9): four headline figures,
 * the lowest scores of one stream over time with its stream control, invitations per month
 * by draw type, and the last 12 months by draw type.
 *
 * oinp-insights.js and periods.js work out the figures, charts.js draws the charts, and
 * insight-parts.js builds the tiles, bars and tables. Every chart has a visible
 * one-sentence summary and a "Show as table" twin with every value, so neither colour nor
 * the tooltip is ever the only way to read the data. Draw titles come from the data, so
 * they are only ever set as text.
 */

import { MONTH_LABEL_WIDTH, drawColumnChart, drawLineChart, showChartMessage } from "./charts.js";
import { byId, element } from "./dom.js";
import { formatDecimal, formatMonthYear, formatNumber, parseCalendarDate } from "./format.js";
import { barRow, countOf, dataTable, dateText, legendItem, tile } from "./insight-parts.js";
import { STREAMS, streamName } from "./oinp-data.js";
import {
  cutoffDays,
  describeUnknown,
  drawType,
  monthlyInvitations,
  oinpYearToDate,
  recentTypes,
  streamCutoffs,
  streamType,
  typeLabel,
  typesIn,
} from "./oinp-insights.js";
import { averageDaysBetweenDraws, describeCount, describePercent, latestDraw } from "./periods.js";

/** Ids of the elements this module fills. Each must exist in oinp.html. */
const IDS = Object.freeze({
  tiles: "oinp-stat-tiles",
  tilesNote: "oinp-tiles-note",
  trendControls: "oinp-trend-controls",
  trendChart: "oinp-trend-chart",
  trendSummary: "oinp-trend-summary",
  trendTable: "oinp-trend-table",
  monthlyLegend: "oinp-monthly-legend",
  monthlyChart: "oinp-monthly-chart",
  monthlySummary: "oinp-monthly-summary",
  monthlyTable: "oinp-monthly-table",
  recentList: "oinp-recent-list",
});

/** What the trend chart plots, as its tooltip names it. */
const VALUE_NAME = "lowest score";

/** The stream charted when the form names no known stream. */
const DEFAULT_STREAM = "foreign-worker";

/**
 * @typedef {import("./oinp-insights.js").OinpDraw} OinpDraw
 * @typedef {import("./oinp-insights.js").CutoffDay} CutoffDay
 * @typedef {import("./oinp-insights.js").Month} Month
 * @typedef {import("./oinp-insights.js").StreamCutoff} StreamCutoff
 * @typedef {import("./oinp-insights.js").TypeTotal} TypeTotal
 */

/**
 * Fill the insights section. Its container must already be visible, so the charts can
 * measure their width.
 * @param {OinpDraw[]} draws Valid draws, newest first. Must not be empty.
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {void}
 */
export function showOinpInsights(draws, now) {
  renderTiles(draws, now);
  renderMonthly(draws, now);
  renderRecent(draws, now);
  const form = byId(IDS.trendControls);
  const update = () => renderTrend(draws, chosenStream(form));
  form.addEventListener("input", update);
  // Enter would submit the form, which the CSP forbids (form-action 'none').
  form.addEventListener("submit", (event) => event.preventDefault());
  update();
}

/**
 * Show the four headline figures, and say which draws the totals leave out.
 * @param {OinpDraw[]} draws
 * @param {number} now
 * @returns {void}
 */
function renderTiles(draws, now) {
  const { year, current, previous } = oinpYearToDate(draws, now);
  const latest = latestDraw(draws, now);
  const tiles = [
    tile(`Invitations in ${year}`, formatNumber(current.invitations),
      describePercent(current.invitations, previous.invitations, year - 1)),
    tile(`Draws in ${year}`, formatNumber(current.draws),
      describeCount(current.draws, previous.draws, year - 1)),
    tile("Days since the last draw", formatNumber(latest.days),
      `${dateText(latest.draw.date)} · ${typeLabel(drawType(latest.draw))}`),
  ];
  const gap = averageDaysBetweenDraws(draws, now);
  if (gap !== null) {
    tiles.push(tile("Average days between draws", formatDecimal(gap), "Over the last 12 months"));
  }
  byId(IDS.tiles).replaceChildren(...tiles);
  const note = byId(IDS.tilesNote);
  note.textContent = describeUnknown(current.unknown + previous.unknown);
  note.hidden = note.textContent === "";
}

/**
 * Read the chosen stream from the trend's form.
 * @param {HTMLElement} form
 * @returns {string} A known stream ID.
 */
function chosenStream(form) {
  const stream = String(new FormData(/** @type {HTMLFormElement} */ (form)).get("stream"));
  return Object.hasOwn(STREAMS, stream) ? stream : DEFAULT_STREAM;
}

/**
 * Draw one stream's lowest score on each draw day, with its summary and table.
 * @param {OinpDraw[]} draws
 * @param {string} stream A stream ID.
 * @returns {void}
 */
function renderTrend(draws, stream) {
  const name = streamName(stream);
  const days = cutoffDays(draws, stream);
  const chart = byId(IDS.trendChart);
  const summary = byId(IDS.trendSummary);
  const table = byId(IDS.trendTable);
  // The "Show as table" control is pointless when there is nothing to tabulate.
  table.closest("details")?.toggleAttribute("hidden", days.length === 0);
  table.replaceChildren();
  if (days.length > 0) {
    table.append(cutoffTable(streamCutoffs(draws, stream), name));
  }
  // A line needs two draw days; before then, a sentence says what there is.
  if (days.length < 2) {
    const none = `No ${name} cut-offs have been published yet.`;
    showChartMessage(chart, days.length === 0 ? none : trendSummary(days, name));
    summary.textContent = "";
    return;
  }
  const label = `Lowest ${name} scores on each draw day since ${dateText(days[0].date)}`;
  const points = days.map(trendPoint);
  drawLineChart(chart, { label, group: streamType(stream), valueName: VALUE_NAME, points });
  summary.textContent = trendSummary(days, name);
}

/**
 * Turn a draw day into a point on the trend line.
 * @param {CutoffDay} day
 * @returns {import("./charts.js").Point}
 */
function trendPoint(day) {
  const draws = countOf(day.draws, "draw", "draws");
  const highest = day.highest > day.lowest ? ` · highest ${formatNumber(day.highest)}` : "";
  return {
    time: Date.parse(day.date),
    value: day.lowest,
    title: dateText(day.date),
    note: `${draws}${highest}`,
  };
}

/**
 * Summarize a stream's trend in one sentence, for every reader and as the chart's text
 * alternative.
 * @param {CutoffDay[]} days Oldest first, not empty.
 * @param {string} name The stream's name.
 * @returns {string}
 */
function trendSummary(days, name) {
  const last = days[days.length - 1];
  const lastDate = dateText(last.date);
  if (days.length === 1) {
    const score = formatNumber(last.lowest);
    return `${name}: 1 draw day so far, on ${lastDate}, with a lowest score of ${score}.`;
  }
  const lows = days.map((d) => d.lowest);
  return (
    `${name}: ${formatNumber(days.length)} draw days since ${dateText(days[0].date)}, ` +
    `with lowest scores from ${formatNumber(Math.min(...lows))} to ` +
    `${formatNumber(Math.max(...lows))}. On the latest, ${lastDate}, it was ` +
    `${formatNumber(last.lowest)}.`
  );
}

/**
 * Build the trend's table: every cut-off of the stream, newest first, with its group
 * column only when some cut-off has a group.
 * @param {StreamCutoff[]} cutoffs Newest first, not empty.
 * @param {string} name The stream's name.
 * @returns {HTMLTableElement}
 */
function cutoffTable(cutoffs, name) {
  const grouped = cutoffs.some((c) => c.group !== null);
  const headings = ["Date", "Draw", ...(grouped ? ["Group"] : []), "Lowest score"];
  const rows = cutoffs.map((c) => [
    dateText(c.date),
    c.title,
    ...(grouped ? [c.group ?? ""] : []),
    formatNumber(c.score),
  ]);
  return dataTable(`${name} cut-offs, newest first`, headings, rows);
}

/**
 * Draw invitations per month, split by draw type, with its legend, summary and table.
 * @param {OinpDraw[]} draws
 * @param {number} now
 * @returns {void}
 */
function renderMonthly(draws, now) {
  const months = monthlyInvitations(draws, now);
  const types = typesIn(draws);
  const thisMonth = months[months.length - 1].month;
  const title = (/** @type {string} */ month) =>
    month === thisMonth ? `${monthText(month)}, so far` : monthText(month);
  const columns = months.map((m) => ({
    label: monthText(m.month),
    title: title(m.month),
    parts: types.map((t) => ({ group: t.id, name: t.label, value: m.types[t.id] })),
    total: m.total,
    note: monthNote(m),
  }));
  byId(IDS.monthlyLegend).replaceChildren(...types.map(legendItem));
  const range = `from ${monthText(months[0].month)} to ${monthText(thisMonth)}`;
  const label = `Invitations per month ${range}, by draw type`;
  drawColumnChart(byId(IDS.monthlyChart), { label, columns, labelWidth: MONTH_LABEL_WIDTH });
  byId(IDS.monthlySummary).textContent = monthlySummary(months, range, title);
  const headings = ["Month", ...types.map((t) => t.label), "Total", "Draws"];
  const rows = [...months].reverse().map((m) => [
    title(m.month),
    ...types.map((t) => formatNumber(m.types[t.id])),
    formatNumber(m.total),
    formatNumber(m.draws),
  ]);
  const table = dataTable("Invitations per month, by draw type", headings, rows);
  byId(IDS.monthlyTable).replaceChildren(table);
}

/**
 * Write a column's tooltip note: its total and its draws.
 * @param {Month} month
 * @returns {string}
 */
function monthNote(month) {
  const draws = countOf(month.draws, "draw", "draws");
  const unknown = month.unknown > 0 ? `, ${formatNumber(month.unknown)} without a number` : "";
  return `Total: ${formatNumber(month.total)} invitations · ${draws}${unknown}`;
}

/**
 * Summarize the months in a few sentences: the total, how many months had draws, the
 * busiest month, and which draws the totals leave out.
 * @param {Month[]} months Oldest first, not empty.
 * @param {string} range Such as "from Jan 2025 to Dec 2026".
 * @param {(month: string) => string} title Names a month, such as "Dec 2026, so far".
 * @returns {string}
 */
function monthlySummary(months, range, title) {
  const total = months.reduce((sum, m) => sum + m.total, 0);
  const active = months.filter((m) => m.draws > 0).length;
  const peak = months.reduce((best, m) => (m.total > best.total ? m : best));
  const unknown = months.reduce((sum, m) => sum + m.unknown, 0);
  const sentences = [
    `${formatNumber(total)} invitations ${range}, with draws in ${formatNumber(active)} of ` +
      `the ${formatNumber(months.length)} months.`,
    `The most were in ${title(peak.month)}: ${formatNumber(peak.total)}.`,
    describeUnknown(unknown),
  ];
  return sentences.filter((sentence) => sentence !== "").join(" ");
}

/**
 * Format a "YYYY-MM" month for reading, such as "Apr 2026".
 * @param {string} month
 * @returns {string}
 */
function monthText(month) {
  return formatMonthYear(/** @type {Date} */ (parseCalendarDate(`${month}-01`)));
}

/**
 * List the last 12 months by draw type, largest number of invitations first, each with a bar.
 * @param {OinpDraw[]} draws
 * @param {number} now
 * @returns {void}
 */
function renderRecent(draws, now) {
  const types = recentTypes(draws, now);
  const list = byId(IDS.recentList);
  if (types.length === 0) {
    list.replaceChildren(element("li", "state", "No draws in the last 12 months."));
    return;
  }
  const most = types[0].invitations;
  list.replaceChildren(...types.map((type) => barRow(recentBar(type), most)));
}

/**
 * Describe one draw type's row in the 12-month list.
 * @param {TypeTotal} type
 * @returns {import("./insight-parts.js").Bar}
 */
function recentBar(type) {
  const draws = countOf(type.draws, "draw", "draws");
  const unknown = type.unknown > 0 ? `, ${formatNumber(type.unknown)} without a number` : "";
  return {
    name: type.label,
    note: `${draws}${unknown}`,
    invitations: type.invitations,
    group: type.type,
  };
}
