/**
 * Fills the "OINP insights" section from the OINP draws (SPEC W9): four headline figures,
 * the lowest scores and invitations of one stream over time with its stream control,
 * invitations per year by draw type, and the last 12 months by draw type.
 *
 * oinp-insights.js and periods.js work out the figures, charts.js draws the charts, and
 * insight-parts.js builds the tiles, bars and tables. Every chart has a visible
 * one-sentence summary and a "Show as table" twin with every value, so neither colour nor
 * the tooltip is ever the only way to read the data. Draw titles come from the data, so
 * they are only ever set as text.
 */

import { drawColumnChart, drawPairedChart, showChartMessage } from "./charts.js";
import { byId, element } from "./dom.js";
import { formatDecimal, formatNumber } from "./format.js";
import { barRow, countOf, dataTable, dateText, legendItem, tile } from "./insight-parts.js";
import { STREAMS, streamName } from "./oinp-data.js";
import {
  describeUnknown,
  drawType,
  oinpYearToDate,
  recentTypes,
  streamDays,
  streamDraws,
  streamType,
  typeLabel,
  typesIn,
  yearlyInvitations,
} from "./oinp-insights.js";
import {
  averageDaysBetweenDraws,
  describeCount,
  describePercent,
  latestDraw,
  yearOf,
} from "./periods.js";

/** Ids of the elements this module fills. Each must exist in oinp.html. */
const IDS = Object.freeze({
  tiles: "oinp-stat-tiles",
  tilesNote: "oinp-tiles-note",
  trendControls: "oinp-trend-controls",
  trendLegend: "oinp-trend-legend",
  trendChart: "oinp-trend-chart",
  trendSummary: "oinp-trend-summary",
  trendTable: "oinp-trend-table",
  yearlyLegend: "oinp-yearly-legend",
  yearlyChart: "oinp-yearly-chart",
  yearlySummary: "oinp-yearly-summary",
  yearlyTable: "oinp-yearly-table",
  recentList: "oinp-recent-list",
});

/** What the trend chart plots, as its tooltip names it. */
const VALUE_NAME = "lowest score";

/** The trend chart's colour group for invitations of draws shared with other streams. */
const SHARED_GROUP = "shared";

/** What the trend's table says where an announcement gave no number or no score. */
const NOT_PUBLISHED = "Not published";

/** The stream charted when the form names no known stream. */
const DEFAULT_STREAM = "foreign-worker";

/**
 * @typedef {import("./oinp-insights.js").OinpDraw} OinpDraw
 * @typedef {import("./oinp-insights.js").StreamDay} StreamDay
 * @typedef {import("./oinp-insights.js").StreamDraw} StreamDraw
 * @typedef {import("./oinp-insights.js").Year} Year
 * @typedef {import("./charts.js").PairedDay} PairedDay
 * @typedef {import("./charts.js").TooltipRow} TooltipRow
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
  renderYearly(draws, now);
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
 * Draw one stream's lowest score and invitations on each draw day, with the legend, summary
 * and table.
 * @param {OinpDraw[]} draws
 * @param {string} stream A stream ID.
 * @returns {void}
 */
function renderTrend(draws, stream) {
  const name = streamName(stream);
  const group = streamType(stream);
  const days = streamDays(draws, stream);
  const chart = byId(IDS.trendChart);
  const summary = byId(IDS.trendSummary);
  const table = byId(IDS.trendTable);
  // The "Show as table" control is pointless when there is nothing to tabulate.
  table.closest("details")?.toggleAttribute("hidden", days.length === 0);
  table.replaceChildren();
  if (days.length > 0) {
    table.append(trendTable(streamDraws(draws, stream), name));
  }
  renderTrendLegend(days.length >= 2 && days.some((d) => d.shared > 0), group, name);
  // A chart needs two draw days; before then, a sentence says what there is.
  if (days.length < 2) {
    const none = `No ${name} draws have been published yet.`;
    showChartMessage(chart, days.length === 0 ? none : trendSummary(days, name));
    summary.textContent = "";
    return;
  }
  drawPairedChart(chart, {
    label: `${name}: lowest score and invitations on each draw day since ${dateText(days[0].date)}`,
    group,
    valueTitle: "Lowest score",
    countTitle: "Invitations",
    days: days.map((day) => trendDay(day, group)),
  });
  summary.textContent = trendSummary(days, name);
}

/**
 * Show the trend's legend while some of its invitations come from shared draws; with only
 * the stream's own, one colour needs no legend.
 * @param {boolean} shown
 * @param {string} group The stream's draw type, which sets its colour.
 * @param {string} name The stream's name.
 * @returns {void}
 */
function renderTrendLegend(shown, group, name) {
  const legend = byId(IDS.trendLegend);
  legend.hidden = !shown;
  legend.replaceChildren(
    ...(shown
      ? [
          legendItem({ id: group, label: `Draws for ${name} only` }),
          legendItem({ id: SHARED_GROUP, label: "Draws shared with other streams" }),
        ]
      : []),
  );
}

/**
 * Turn a draw day into a slot of the paired chart.
 * @param {StreamDay} day
 * @param {string} group The stream's draw type, which sets its colour.
 * @returns {PairedDay}
 */
function trendDay(day, group) {
  const draws = countOf(day.draws, "draw", "draws");
  const spread = day.highest !== null && day.highest !== day.lowest;
  const highest = spread ? ` · highest ${formatNumber(/** @type {number} */ (day.highest))}` : "";
  const unknown = day.unknown > 0 ? ` · ${formatNumber(day.unknown)} without a number` : "";
  return {
    year: yearOf(day.date),
    title: dateText(day.date),
    value: day.lowest,
    parts: [
      { group, value: day.own },
      { group: SHARED_GROUP, value: day.shared },
    ],
    rows: trendRows(day, group),
    note: `${draws}${highest}${unknown}`,
  };
}

/**
 * List a draw day's tooltip rows: its lowest score, then its invitations, the stream's own
 * apart from those of shared draws.
 * @param {StreamDay} day
 * @param {string} group The stream's draw type, which sets its colour.
 * @returns {TooltipRow[]}
 */
function trendRows(day, group) {
  const rows = [
    day.lowest === null
      ? { group, value: "No", label: "score published" }
      : { group, value: formatNumber(day.lowest), label: VALUE_NAME },
  ];
  if (day.own > 0 || day.shared === 0) {
    const label = day.shared > 0 ? "invitations for this stream only" : "invitations";
    rows.push({ group, value: formatNumber(day.own), label });
  }
  if (day.shared > 0) {
    const label = "invitations in draws shared with other streams";
    rows.push({ group: SHARED_GROUP, value: formatNumber(day.shared), label });
  }
  return rows;
}

/**
 * Summarize a stream's draw days in a few sentences, for every reader and as the chart's
 * text alternative: the days and invitations, the range of lowest scores, and which draws
 * the totals leave out.
 * @param {StreamDay[]} days Oldest first, not empty.
 * @param {string} name The stream's name.
 * @returns {string}
 */
function trendSummary(days, name) {
  const sum = (/** @type {(day: StreamDay) => number} */ pick) =>
    days.reduce((total, day) => total + pick(day), 0);
  const invitations = describeInvitations(sum((d) => d.own), sum((d) => d.shared));
  const first =
    days.length === 1
      ? `${name}: 1 draw day so far, ${dateText(days[0].date)}, with ` +
        `${countOf(days[0].draws, "draw", "draws")} and ${invitations}.`
      : `${name}: ${formatNumber(days.length)} draw days since ${dateText(days[0].date)}, ` +
        `with ${invitations}.`;
  const sentences = [first, describeScores(days), describeUnknown(sum((d) => d.unknown))];
  return sentences.filter((sentence) => sentence !== "").join(" ");
}

/**
 * Describe a stream's invitations, saying how many came from draws shared with other
 * streams.
 * @param {number} own
 * @param {number} shared
 * @returns {string} Such as "39,239 invitations, 20,997 of them in shared draws".
 */
function describeInvitations(own, shared) {
  const total = `${formatNumber(own + shared)} invitations`;
  return shared === 0
    ? total
    : `${total}, ${formatNumber(shared)} of them in draws shared with other streams`;
}

/**
 * Describe the range of a stream's lowest scores, and the latest.
 * @param {StreamDay[]} days Oldest first.
 * @returns {string}
 */
function describeScores(days) {
  const scored = days.filter((day) => day.lowest !== null);
  const lows = scored.map((day) => /** @type {number} */ (day.lowest));
  if (scored.length === 0) {
    return "No score was published.";
  }
  const last = scored[scored.length - 1];
  const lastText = `${formatNumber(lows[lows.length - 1])}, on ${dateText(last.date)}`;
  // With one draw day, the sentence before has already given its date.
  if (days.length === 1) {
    return `Its lowest score was ${formatNumber(lows[0])}.`;
  }
  if (scored.length === 1) {
    return `The only published lowest score was ${lastText}.`;
  }
  return (
    `Lowest scores ranged from ${formatNumber(Math.min(...lows))} to ` +
    `${formatNumber(Math.max(...lows))}; the latest was ${lastText}.`
  );
}

/**
 * Build the trend's table: every draw that included the stream, newest first, with its
 * cut-offs for the stream, its invitations, and the other streams it covered.
 * @param {StreamDraw[]} rows Newest first, not empty.
 * @param {string} name The stream's name.
 * @returns {HTMLTableElement}
 */
function trendTable(rows, name) {
  const headings = ["Date", "Draw", "Lowest score", "Invitations", "Other streams in the draw"];
  const cells = rows.map((row) => [
    dateText(row.date),
    row.title,
    scoresText(row.cutoffs),
    row.invitations === null ? NOT_PUBLISHED : formatNumber(row.invitations),
    row.others.length === 0 ? "None" : row.others.map(streamName).join(", "),
  ]);
  return dataTable(`${name} draws, newest first`, headings, cells);
}

/**
 * Write a draw's cut-offs for one stream, each with its group when it has one.
 * @param {StreamDraw["cutoffs"]} cutoffs
 * @returns {string} Such as "57", or "89 (TEER 0–3), 83 (TEER 4–5)".
 */
function scoresText(cutoffs) {
  if (cutoffs.length === 0) {
    return NOT_PUBLISHED;
  }
  const score = (/** @type {StreamDraw["cutoffs"][number]} */ c) =>
    c.group === null ? formatNumber(c.score) : `${formatNumber(c.score)} (${c.group})`;
  return cutoffs.map(score).join(", ");
}

/**
 * Draw invitations per year, split by draw type, with its legend, summary and table.
 * @param {OinpDraw[]} draws
 * @param {number} now
 * @returns {void}
 */
function renderYearly(draws, now) {
  const years = yearlyInvitations(draws, now);
  const types = typesIn(draws);
  const thisYear = years[years.length - 1].year;
  const title = (/** @type {number} */ year) =>
    year === thisYear ? `${year}, so far` : String(year);
  const columns = years.map((y) => ({
    label: String(y.year),
    title: title(y.year),
    parts: types.map((t) => ({ group: t.id, name: t.label, value: y.types[t.id] })),
    total: y.total,
    note: yearNote(y),
  }));
  byId(IDS.yearlyLegend).replaceChildren(...types.map(legendItem));
  const range = `from ${years[0].year} to ${thisYear}`;
  drawColumnChart(byId(IDS.yearlyChart), {
    label: `Invitations per year ${range}, by draw type`,
    columns,
  });
  byId(IDS.yearlySummary).textContent = yearlySummary(years, range, title);
  const headings = ["Year", ...types.map((t) => t.label), "Total", "Draws"];
  const rows = [...years].reverse().map((y) => [
    title(y.year),
    ...types.map((t) => formatNumber(y.types[t.id])),
    formatNumber(y.total),
    formatNumber(y.draws),
  ]);
  const table = dataTable("Invitations per year, by draw type", headings, rows);
  byId(IDS.yearlyTable).replaceChildren(table);
}

/**
 * Write a column's tooltip note: its total and its draws.
 * @param {Year} year
 * @returns {string}
 */
function yearNote(year) {
  const draws = countOf(year.draws, "draw", "draws");
  const unknown = year.unknown > 0 ? `, ${formatNumber(year.unknown)} without a number` : "";
  return `Total: ${formatNumber(year.total)} invitations · ${draws}${unknown}`;
}

/**
 * Summarize the years in a few sentences: the total, the busiest year, and which draws the
 * totals leave out.
 * @param {Year[]} years Oldest first, not empty.
 * @param {string} range Such as "from 2021 to 2026".
 * @param {(year: number) => string} title Names a year, such as "2026, so far".
 * @returns {string}
 */
function yearlySummary(years, range, title) {
  const total = years.reduce((sum, y) => sum + y.total, 0);
  const peak = years.reduce((best, y) => (y.total > best.total ? y : best));
  const unknown = years.reduce((sum, y) => sum + y.unknown, 0);
  const sentences = [
    `${formatNumber(total)} invitations ${range}.`,
    `The most were in ${title(peak.year)}: ${formatNumber(peak.total)}.`,
    describeUnknown(unknown),
  ];
  return sentences.filter((sentence) => sentence !== "").join(" ");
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
