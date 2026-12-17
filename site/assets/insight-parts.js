/**
 * The pieces both insights sections are built from (SPEC W7, W9): headline figures, legend
 * entries, the bars of the "last 12 months" list, and the data table that is every chart's
 * "Show as table" twin. All text is set with textContent, through dom.js.
 */

import { element } from "./dom.js";
import { formatCalendarDate, formatNumber, parseCalendarDate } from "./format.js";

/** Text that is a formatted whole number, such as "3,000", in a table cell. */
const NUMBER_TEXT = /^\d[\d,]*$/;

/**
 * A column whose cells are all at most this many characters, such as dates and groups like
 * "TEER 0–3", stays on one line, so a column of long titles beside it can't squeeze it.
 */
const SHORT_TEXT = 16;

/**
 * @typedef {object} Bar One row of a "last 12 months" list.
 * @property {string} name What the row counts, such as a program.
 * @property {string} note Shown muted after the name, such as "3 rounds".
 * @property {number} invitations The row's total, which sets its bar's length.
 * @property {string} group The id whose colour class ("group-<id>") fills the bar.
 */

/**
 * @typedef {object} Series One colour of a chart, as its legend names it.
 * @property {string} id The id whose colour class ("group-<id>") paints it.
 * @property {string} label
 */

/**
 * Count things in words, such as "1 draw" or "3 draws". A no-break space keeps the number
 * and its noun on one line.
 * @param {number} count
 * @param {string} singular
 * @param {string} plural
 * @returns {string}
 */
export function countOf(count, singular, plural) {
  return `${formatNumber(count)}\u00a0${count === 1 ? singular : plural}`;
}

/**
 * Build one headline figure: a label, a large value, and a line of detail.
 * @param {string} label
 * @param {string} value
 * @param {string} detail
 * @returns {HTMLLIElement}
 */
export function tile(label, value, detail) {
  const item = element("li", "card");
  item.append(
    element("p", "stat-label", label),
    element("p", "stat-value", value),
    element("p", "stat-detail", detail),
  );
  return item;
}

/**
 * Build one legend entry: a colour swatch beside the series' name, in text colour.
 * @param {Series} series
 * @returns {HTMLLIElement}
 */
export function legendItem(series) {
  const item = element("li");
  const swatch = element("span", `legend-swatch group-${series.id}`);
  swatch.setAttribute("aria-hidden", "true");
  item.append(swatch, series.label);
  return item;
}

/**
 * Build one row of a "last 12 months" list: the name and its note, the invitations, and a
 * bar to compare them by.
 * @param {Bar} bar
 * @param {number} most The largest number of invitations in the list, which fills a bar.
 * @returns {HTMLLIElement}
 */
export function barRow(bar, most) {
  const name = element("span", "bar-name", bar.name);
  // A no-break space after the dot keeps it with the note when the line wraps.
  name.append(element("span", "bar-note", ` ·\u00a0${bar.note}`));
  const value = element("span", "bar-value", formatNumber(bar.invitations));
  value.append(element("span", "visually-hidden", " invitations"));
  const fill = element("span", `bar-fill group-${bar.group}`);
  // CSSOM sizing: the CSP blocks style attributes in markup, but not this.
  fill.style.width = `${most === 0 ? 0 : (bar.invitations / most) * 100}%`;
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
export function dataTable(caption, headings, rows) {
  const classes = headings.map((_, i) => columnClass(rows.map((row) => row[i]), i));
  const headRow = element("tr");
  headings.forEach((heading, i) => {
    const th = element("th", classes[i], heading);
    th.setAttribute("scope", "col");
    headRow.append(th);
  });
  const head = element("thead");
  head.append(headRow);
  const body = element("tbody");
  body.append(...rows.map((cells) => tableRow(cells, classes)));
  const table = element("table");
  table.append(element("caption", undefined, caption), head, body);
  return table;
}

/**
 * Choose the class of a table column from its cells.
 * @param {string[]} cells The column's text, top to bottom.
 * @param {number} index The column's place; the first labels the rows.
 * @returns {string | undefined}
 */
function columnClass(cells, index) {
  // A column of numbers is right-aligned, heading included, so its digits line up.
  const numeric = index > 0 && cells.every((text) => NUMBER_TEXT.test(text));
  const short = cells.every((text) => text.length <= SHORT_TEXT);
  const names = [numeric ? "numeric" : "", short ? "nowrap" : ""].filter((name) => name !== "");
  return names.length === 0 ? undefined : names.join(" ");
}

/**
 * Build one table row. The first cell labels the row.
 * @param {string[]} cells
 * @param {(string | undefined)[]} classes Each column's class, from columnClass().
 * @returns {HTMLTableRowElement}
 */
function tableRow(cells, classes) {
  const row = element("tr");
  cells.forEach((text, i) => {
    const cell = element(i === 0 ? "th" : "td", classes[i], text);
    if (i === 0) {
      cell.setAttribute("scope", "row");
    }
    row.append(cell);
  });
  return row;
}

/**
 * Format a "YYYY-MM-DD" date for reading, such as "Dec 15, 2024".
 * @param {string} date A date already checked with parseCalendarDate.
 * @returns {string}
 */
export function dateText(date) {
  return formatCalendarDate(/** @type {Date} */ (parseCalendarDate(date)));
}
