/**
 * Fills the OINP page (oinp.html) from oinp_draws.json: the draws table, 10 draws at a time,
 * and the section's link to Ontario's updates page (SPEC W8), then the insights (W9), which
 * oinp-dashboard.js draws. The header and banner are filled by status.js.
 *
 * Everything in site/data/ comes from outside sources, so text is only set with
 * textContent, a URL becomes a link only if it is a web address, and a draw with a missing
 * or wrongly typed field is skipped (data.js, oinp-data.js).
 */

import { isWebUrl, keepValid, listField } from "./data.js";
import { byId, element, linkOrText, timeElement } from "./dom.js";
import { formatCalendarDate, formatNumber, parseCalendarDate } from "./format.js";
import { showOinpInsights } from "./oinp-dashboard.js";
import { cutoffLines, isOinpDraw, pageUrl } from "./oinp-data.js";
import { DRAWS_PAGE, countText, nextCount } from "./paging.js";
import { showContent, showMessage } from "./status.js";

/** Ids of the elements this module fills. Each must exist in oinp.html. */
const IDS = Object.freeze({
  rows: "oinp-rows",
  count: "oinp-draws-count",
  more: "oinp-draws-more",
  sourceLink: "oinp-source-link",
});

/** Each section's message element and the element that holds its content. */
const SECTIONS = Object.freeze({
  draws: { state: "oinp-draws-state", content: "oinp-table-wrap" },
  insights: { state: "oinp-insights-state", content: "oinp-insights-content" },
});

/** What each section says when it has nothing to show or its file failed (SPEC W6). */
const MESSAGES = Object.freeze({
  empty: "No OINP draws have been recorded yet.",
  error: "The OINP draws couldn't be loaded. Try again later, or see the updates on ontario.ca.",
  insightsEmpty: "There are no OINP draws to chart yet.",
  insightsError: "The OINP insights couldn't be loaded. Try again later.",
});

/** Shown where an announcement gives no number of invitations or no score. */
const NOT_PUBLISHED = "Not published";

/**
 * Return the usable draws from oinp_draws.json, newest first as stored (SPEC §5.5).
 * @param {unknown} data The parsed oinp_draws.json.
 * @returns {object[]} The draws that have every field the page needs.
 * @throws {import("./data.js").DataError} If the file has no draws list.
 */
export function oinpDraws(data) {
  return keepValid(listField(data, "draws", "oinp_draws.json"), isOinpDraw, "oinp_draws.json");
}

/**
 * Fill the table with the 10 most recent draws, and let "View more" add 10 more at a time.
 * Point the section's "See all" link at the newest draw's yearly page.
 * @param {unknown} data The parsed oinp_draws.json.
 * @returns {void}
 * @throws {import("./data.js").DataError} If the file has no draws list.
 */
export function renderOinpDraws(data) {
  const draws = oinpDraws(data);
  if (draws.length === 0) {
    showMessage(SECTIONS.draws, MESSAGES.empty, false);
    return;
  }
  if (isWebUrl(draws[0].url)) {
    byId(IDS.sourceLink).setAttribute("href", pageUrl(draws[0].url));
  }
  const more = byId(IDS.more);
  more.addEventListener("click", () => {
    showMoreDraws(draws);
    // Once every draw shows, the button disappears, so focus moves to the table instead of
    // falling back to the top of the page.
    if (more.hidden) {
      byId(SECTIONS.draws.content).focus();
    }
  });
  byId(IDS.rows).replaceChildren();
  showMoreDraws(draws);
  showContent(SECTIONS.draws);
}

/**
 * Put the draws section in its error state after its data file failed (SPEC W6).
 * @returns {void}
 */
export function showOinpDrawsError() {
  showMessage(SECTIONS.draws, MESSAGES.error, true);
}

/**
 * Fill the insights section from the draws: figures, trends and charts (SPEC W9).
 * @param {unknown} data The parsed oinp_draws.json.
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {void}
 * @throws {import("./data.js").DataError} If the file has no draws list.
 */
export function renderOinpInsights(data, now) {
  const draws = oinpDraws(data);
  if (draws.length === 0) {
    showMessage(SECTIONS.insights, MESSAGES.insightsEmpty, false);
    return;
  }
  // The charts measure their container, so it must be visible before they are drawn.
  showContent(SECTIONS.insights);
  showOinpInsights(/** @type {import("./oinp-insights.js").OinpDraw[]} */ (draws), now);
}

/**
 * Put the insights section in its error state after its data failed (SPEC W6).
 * @returns {void}
 */
export function showOinpInsightsError() {
  showMessage(SECTIONS.insights, MESSAGES.insightsError, true);
}

/**
 * Add the next 10 draws to the table, and update its count and "View more" button.
 * @param {object[]} draws Every valid draw, newest first.
 * @returns {void}
 */
function showMoreDraws(draws) {
  const rows = byId(IDS.rows);
  const shown = rows.children.length;
  const next = nextCount(shown, draws.length, DRAWS_PAGE);
  rows.append(...draws.slice(shown, next).map(drawRow));
  const count = byId(IDS.count);
  count.textContent = countText(next, draws.length, "draw", "draws");
  count.hidden = false;
  byId(IDS.more).hidden = next >= draws.length;
}

/**
 * Build one table row for a draw: its date, its linked title, the invitations, and the
 * lowest score of each stream. The title labels the row for screen readers. On phones the
 * row is laid out as a card.
 * @param {object} draw A draw that passed isOinpDraw.
 * @returns {HTMLTableRowElement}
 */
function drawRow(draw) {
  const title = element("th", "oinp-title");
  title.scope = "row";
  title.setAttribute("role", "rowheader");
  title.append(linkOrText(draw.url, draw.title));
  const date = timeElement(draw.date, formatCalendarDate(parseCalendarDate(draw.date)));
  const row = element("tr");
  // The roles repeat what the elements already mean, because some browsers stop reporting
  // a table to screen readers once its rows are restyled, as they are on phones.
  row.setAttribute("role", "row");
  row.append(
    cell([date], "nowrap oinp-date"),
    title,
    cell(invitationsContent(draw.invitations), "numeric oinp-invitations"),
    cell([cutoffList(draw)], "oinp-cutoffs"),
  );
  return row;
}

/**
 * Build the invitations cell's content, such as "1,069", with " invitations" after it on
 * phones, where the column heading is hidden. Without a number, phones show "Invitations:
 * Not published".
 * @param {number | null} invitations
 * @returns {(string | Node)[]}
 */
function invitationsContent(invitations) {
  if (invitations === null) {
    return [phoneLabel("Invitations: "), element("span", "not-published", NOT_PUBLISHED)];
  }
  const noun = invitations === 1 ? " invitation" : " invitations";
  return [formatNumber(invitations), phoneLabel(noun)];
}

/**
 * Build a label that only the phone layout shows, where the column headings are hidden.
 * Screen readers skip it, because they announce the headings instead.
 * @param {string} text
 * @returns {HTMLSpanElement}
 */
function phoneLabel(text) {
  const label = element("span", "cell-label", text);
  label.setAttribute("aria-hidden", "true");
  return label;
}

/**
 * Build the list of a draw's streams with their lowest scores, such as "Foreign Worker 63".
 * A stream with no published score says so in words.
 * @param {object} draw A draw that passed isOinpDraw.
 * @returns {HTMLUListElement}
 */
function cutoffList(draw) {
  const list = element("ul", "cutoff-list");
  for (const line of cutoffLines(draw)) {
    const name = element("span", "cutoff-name", line.stream);
    if (line.group !== null) {
      name.append(" ", element("span", "cutoff-group", line.group));
    }
    const score =
      line.score === null
        ? element("span", "not-published", NOT_PUBLISHED)
        : element("span", "score", formatNumber(line.score));
    const item = element("li");
    item.append(name, " ", score);
    list.append(item);
  }
  return list;
}

/**
 * Build one cell of a draw's row.
 * @param {(string | Node)[]} content Text, added as text nodes, and elements.
 * @param {string} className
 * @returns {HTMLTableCellElement}
 */
function cell(content, className) {
  const td = element("td", className);
  td.setAttribute("role", "cell");
  td.append(...content);
  return td;
}
