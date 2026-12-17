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
  name.append(element("span", "bar-note", ` · ${bar.note}`));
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
 * Format a "YYYY-MM-DD" date for reading, such as "Dec 15, 2024".
 * @param {string} date A date already checked with parseCalendarDate.
 * @returns {string}
 */
export function dateText(date) {
  return formatCalendarDate(/** @type {Date} */ (parseCalendarDate(date)));
}
