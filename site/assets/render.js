/**
 * Fills each section of the page from the data files (SPEC W1–W4, W6, W7).
 *
 * Everything in site/data/ comes from outside sources, so it is treated as untrusted:
 * - text is only ever set with textContent, so markup in it shows as plain text;
 * - a URL becomes a link only if it starts with http:// or https://;
 * - a record with missing or wrongly typed fields is skipped, not shown half-broken;
 * - a file without the expected top-level shape puts its section in the error state.
 */

import { showInsights } from "./dashboard.js";
import { byId, element } from "./dom.js";
import { PARAMS } from "./filters.js";
import { checkHealth, healthMessage } from "./health.js";
import { DRAWS_PAGE, countText, nextCount } from "./paging.js";
import { orderWatchedPages } from "./watches.js";
import {
  formatCalendarDate,
  formatDate,
  formatDateTime,
  formatNumber,
  parseCalendarDate,
  parseTimestamp,
} from "./format.js";

/** Only these schemes may become links, which keeps out javascript: and data: URLs. */
const WEB_URL_PATTERN = /^https?:\/\//;

/** Ids of the elements this module fills. Each must exist in index.html. */
const IDS = Object.freeze({
  lastUpdated: "last-updated",
  healthBanner: "health-banner",
  healthMessage: "health-message",
  drawsRows: "draws-rows",
  drawsCount: "draws-count",
  drawsMore: "draws-more",
  changesList: "changes-list",
  newsFilters: "news-filters",
  tagFilter: "tag-filter",
  tagOptions: "tag-options",
  newsCount: "news-count",
  newsList: "news-list",
  newsMore: "news-more",
});

/** For each section, its message element and the element that holds its data. */
const SECTIONS = Object.freeze({
  draws: { state: "draws-state", content: "draws-table-wrap" },
  changes: { state: "changes-state", content: "changes-list" },
  news: { state: "news-state", content: "news-list" },
  insights: { state: "insights-state", content: "insights-content" },
});

/** What each section says when it has nothing to show or its file failed (SPEC W6). */
const MESSAGES = Object.freeze({
  lastUpdatedError: "unavailable",
  drawsEmpty: "No Express Entry draws have been recorded yet.",
  drawsError: "The draws couldn't be loaded. Try again later, or see all rounds on canada.ca.",
  changesEmpty: "No official pages are being watched yet.",
  changesError: "The watched pages couldn't be loaded. Try again later.",
  newsEmpty: "No news has been collected yet.",
  newsNoMatch: "No news matches these filters. Try fewer tags or different search words.",
  newsError: "The news couldn't be loaded. Try again later.",
  insightsEmpty: "There are no Express Entry draws to chart yet.",
  insightsError: "The insights couldn't be loaded. Try again later.",
});

/**
 * How each jurisdiction id in the data is shown: its name, and the letters on its icon
 * tile. An unknown id is shown as it is, on a grey tile.
 */
const JURISDICTIONS = Object.freeze({
  federal: { label: "Federal", short: "CA" },
  ontario: { label: "Ontario", short: "ON" },
});

/** How many letters of an unknown jurisdiction's id go on its icon tile. */
const ICON_LETTERS = 2;

/** The text marker for a page that changed recently. The words carry the meaning. */
const RECENT_LABEL = "Changed recently";

/** Marks a section's loading message. The draws one holds the table's space until then. */
const LOADING_CLASS = "state-loading";

/** A data file that doesn't have the shape the page expects. */
export class DataError extends Error {
  /**
   * @param {string} message What is wrong, for the browser console.
   */
  constructor(message) {
    super(message);
    this.name = "DataError";
  }
}

/**
 * Show when the data was last updated, in the visitor's time zone (SPEC W1).
 * @param {unknown} meta The parsed meta.json.
 * @returns {void}
 * @throws {DataError} If meta.json has no valid generated_at.
 */
export function renderLastUpdated(meta) {
  const generatedAt = isRecord(meta) ? meta.generated_at : undefined;
  const date = parseTimestamp(generatedAt);
  if (date === null) {
    throw new DataError('meta.json has no valid "generated_at"');
  }
  const time = byId(IDS.lastUpdated);
  time.dateTime = generatedAt;
  time.title = generatedAt;
  time.textContent = formatDateTime(date);
}

/**
 * Show the warning banner if any source's data is out of date (SPEC W1).
 * @param {unknown} meta The parsed meta.json.
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {void}
 * @throws {DataError} If meta.json has no sources list.
 */
export function renderHealth(meta, now) {
  const sources = keepValid(listField(meta, "sources", "meta.json"), isSourceStatus, "meta.json");
  const message = healthMessage(checkHealth(sources, now));
  if (message !== null) {
    byId(IDS.healthMessage).textContent = message;
  }
  byId(IDS.healthBanner).hidden = message === null;
}

/**
 * Show that the last update time is unknown.
 * @returns {void}
 */
export function showLastUpdatedError() {
  byId(IDS.lastUpdated).textContent = MESSAGES.lastUpdatedError;
}

/**
 * Fill the draws table with the 10 most recent rounds, and let "View more" add 10 more at
 * a time (SPEC W2).
 * @param {unknown} data The parsed draws.json.
 * @returns {void}
 * @throws {DataError} If draws.json has no draws list.
 */
export function renderDraws(data) {
  const draws = drawItems(data);
  if (draws.length === 0) {
    showMessage("draws", MESSAGES.drawsEmpty, false);
    return;
  }
  const more = byId(IDS.drawsMore);
  more.addEventListener("click", () => {
    showMoreDraws(draws);
    // Once every round shows, the button disappears, so focus moves to the table instead
    // of falling back to the top of the page.
    if (more.hidden) {
      byId(SECTIONS.draws.content).focus();
    }
  });
  byId(IDS.drawsRows).replaceChildren();
  showMoreDraws(draws);
  showContent("draws");
}

/**
 * Add the next 10 rounds to the draws table, and update its count and "View more" button.
 * @param {object[]} draws Every valid draw, newest round first as draws.json stores them.
 * @returns {void}
 */
function showMoreDraws(draws) {
  const rows = byId(IDS.drawsRows);
  const shown = rows.children.length;
  const next = nextCount(shown, draws.length, DRAWS_PAGE);
  rows.append(...draws.slice(shown, next).map(drawRow));
  const count = byId(IDS.drawsCount);
  count.textContent = countText(next, draws.length, "round", "rounds");
  count.hidden = false;
  byId(IDS.drawsMore).hidden = next >= draws.length;
}

/**
 * Return the usable draws from draws.json, newest round first as stored (SPEC §5.2).
 * @param {unknown} data The parsed draws.json.
 * @returns {object[]} The draws that have every field the table and charts need.
 * @throws {DataError} If draws.json has no draws list.
 */
export function drawItems(data) {
  return keepValid(listField(data, "draws", "draws.json"), isDraw, "draws.json");
}

/**
 * Fill the insights section from the draws: figures, trends and charts (SPEC W7).
 * @param {unknown} data The parsed draws.json.
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {void}
 * @throws {DataError} If draws.json has no draws list.
 */
export function renderInsights(data, now) {
  const draws = drawItems(data);
  if (draws.length === 0) {
    showMessage("insights", MESSAGES.insightsEmpty, false);
    return;
  }
  // Shown first, so the charts can measure the width they have.
  showContent("insights");
  showInsights(draws, now);
}

/**
 * List every watched page, with recent changes first and marked (SPEC W3).
 * @param {unknown} data The parsed watches.json.
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {void}
 * @throws {DataError} If watches.json has no pages list.
 */
export function renderWatchedPages(data, now) {
  const pages = keepValid(listField(data, "pages", "watches.json"), isPage, "watches.json");
  if (pages.length === 0) {
    showMessage("changes", MESSAGES.changesEmpty, false);
    return;
  }
  const items = orderWatchedPages(pages, now).map(watchedPageItem);
  byId(IDS.changesList).replaceChildren(...items);
  showContent("changes");
}

/**
 * Return the usable news items from news.json, newest first as stored (SPEC §5.1).
 * @param {unknown} data The parsed news.json.
 * @returns {object[]} The items that have every field the list needs.
 * @throws {DataError} If news.json has no items list.
 */
export function newsItems(data) {
  return keepValid(listField(data, "items", "news.json"), isNewsItem, "news.json");
}

/**
 * Show the first news items in the news list, or a message if there are none (SPEC W4).
 * "View more" appears when some items don't fit within the limit.
 * @param {object[]} items Items from newsItems(), after filtering.
 * @param {boolean} filtered Whether filters are set, which changes what "none" means.
 * @param {number} limit Show at most this many items.
 * @returns {void}
 */
export function renderNewsList(items, filtered, limit) {
  byId(IDS.newsMore).hidden = items.length <= limit;
  if (items.length === 0) {
    showMessage("news", filtered ? MESSAGES.newsNoMatch : MESSAGES.newsEmpty, false);
    return;
  }
  byId(IDS.newsList).replaceChildren(...items.slice(0, limit).map(newsItem));
  showContent("news");
}

/**
 * Say how many news items show out of those that match the filters. The element is a live
 * region, so screen readers announce the new count after each change. With no matches it
 * hides, and the list's own message says so.
 * @param {number} shown
 * @param {number} matching
 * @returns {void}
 */
export function renderNewsCount(shown, matching) {
  const count = byId(IDS.newsCount);
  count.textContent = countText(shown, matching, "news item", "news items");
  count.hidden = matching === 0;
}

/**
 * Call a function when "View more" is pressed under the news list.
 * @param {() => void} listener
 * @returns {void}
 */
export function onViewMoreNews(listener) {
  byId(IDS.newsMore).addEventListener("click", listener);
}

/**
 * Move keyboard focus to a news item's link, such as the first one "View more" revealed.
 * @param {number} index The item's position in the list, from 0.
 * @returns {void}
 */
export function focusNewsItem(index) {
  byId(IDS.newsList).children[index]?.querySelector("a")?.focus();
}

/**
 * Offer one checkbox per tag in the tag filter, or hide the filter if there are no tags.
 * @param {string[]} tags From availableTags().
 * @returns {void}
 */
export function renderTagOptions(tags) {
  byId(IDS.tagOptions).replaceChildren(...tags.map(tagOption));
  byId(IDS.tagFilter).hidden = tags.length === 0;
}

/**
 * Hide the filters, the count and "View more", when there is no news to filter.
 * @returns {void}
 */
export function hideNewsControls() {
  byId(IDS.newsFilters).hidden = true;
  byId(IDS.newsCount).hidden = true;
  byId(IDS.newsMore).hidden = true;
}

/**
 * Put a section in its error state after its data file failed (SPEC W6).
 * @param {"draws" | "changes" | "news" | "insights"} section
 * @returns {void}
 */
export function showError(section) {
  showMessage(section, MESSAGES[`${section}Error`], true);
}

/**
 * Build one table row for a draw. The round number labels the row for screen readers.
 * On phones the row is laid out as a small card, where short labels such as "Round" stand
 * in for the hidden column headings.
 * @param {object} draw A draw that passed isDraw.
 * @returns {HTMLTableRowElement}
 */
function drawRow(draw) {
  const round = element("th", "draw-round");
  round.scope = "row";
  round.setAttribute("role", "rowheader");
  round.append(phoneLabel("Round "), draw.round);
  const date = timeElement(draw.date, formatCalendarDate(parseCalendarDate(draw.date)));
  const invited = draw.invitations === 1 ? " invitation" : " invitations";
  const score = element("span", "score", formatNumber(draw.crs_cutoff));
  const row = element("tr");
  // The roles repeat what the elements already mean, because some browsers stop reporting
  // a table to screen readers once its rows are restyled, as they are on phones.
  row.setAttribute("role", "row");
  row.append(
    round,
    cell([phoneLabel("· "), date], "nowrap draw-date"),
    cell([draw.category], "draw-category"),
    cell([formatNumber(draw.invitations), phoneLabel(invited)], "numeric draw-invitations"),
    cell([phoneLabel("CRS"), score], "numeric draw-score"),
  );
  return row;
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

/**
 * Build a label that only the phone layout of the draws shows, where the column headings
 * are hidden. Screen readers skip it, because they announce the headings instead.
 * @param {string} text
 * @returns {HTMLSpanElement}
 */
function phoneLabel(text) {
  const label = element("span", "cell-label", text);
  label.setAttribute("aria-hidden", "true");
  return label;
}

/**
 * Build one item of the watched pages list: the linked name, its status, and the page's
 * opening text, quoted so it isn't mistaken for a description of the change.
 * @param {import("./watches.js").PageEntry} entry From orderWatchedPages().
 * @returns {HTMLLIElement}
 */
function watchedPageItem(entry) {
  const { page, changedAt, recent } = entry;
  const heading = element("h3");
  heading.append(linkOrText(page.url, page.name, "card-link"));
  const details = element("div");
  details.append(heading, watchedPageStatus(page, changedAt, recent));
  if (page.snippet !== "") {
    const quote = element("blockquote", "snippet");
    quote.append(element("p", undefined, page.snippet));
    details.append(quote);
  }
  const item = element("li", "card page-card");
  item.append(jurisdictionIcon(page.jurisdiction), details);
  return item;
}

/**
 * Build the icon tile for a jurisdiction, such as "ON" on a blue tile. It only repeats
 * the jurisdiction named in the status line, so screen readers skip it.
 * @param {string} jurisdiction A jurisdiction id from the data.
 * @returns {HTMLSpanElement}
 */
function jurisdictionIcon(jurisdiction) {
  const short = JURISDICTIONS[jurisdiction]?.short ?? jurisdiction.slice(0, ICON_LETTERS);
  const icon = element("span", "page-icon", short.toUpperCase());
  icon.setAttribute("aria-hidden", "true");
  // A data attribute, not a class: the value comes from the data, and CSS styles only
  // the ids it knows.
  icon.dataset.jurisdiction = jurisdiction;
  return icon;
}

/**
 * Build a watched page's status line, such as "Ontario · Last changed … · Checked …".
 * @param {object} page A page that passed isPage.
 * @param {Date | null} changedAt When the page last changed, or null if it never has.
 * @param {boolean} recent Whether the change is recent enough to mark.
 * @returns {HTMLParagraphElement}
 */
function watchedPageStatus(page, changedAt, recent) {
  const status = element("p", "item-meta");
  if (recent) {
    status.append(element("span", "badge", RECENT_LABEL), " ");
  }
  status.append(`${JURISDICTIONS[page.jurisdiction]?.label ?? page.jurisdiction} · `);
  if (changedAt === null) {
    status.append("No change detected yet");
  } else {
    status.append(recent ? "Changed " : "Last changed ");
    status.append(timeElement(page.last_changed_at, formatDateTime(changedAt)));
  }
  const checkedAt = parseTimestamp(page.last_checked_at);
  status.append(" · Checked ", timeElement(page.last_checked_at, formatDateTime(checkedAt)));
  return status;
}

/**
 * Build one news item: linked title, source, date, the source's summary, and tags.
 * @param {object} news An item that passed isNewsItem.
 * @returns {HTMLLIElement}
 */
function newsItem(news) {
  const heading = element("h3");
  heading.append(linkOrText(news.url, news.title, "card-link"));
  // The source and date come after the title for screen readers; CSS shows them above it.
  const published = parseTimestamp(news.published_at);
  const meta = element("p", "eyebrow", `${news.source_name} · `);
  meta.append(timeElement(news.published_at, formatDate(published), formatDateTime(published)));
  const item = element("li", "card news-card");
  item.append(heading, meta);
  if (news.summary !== undefined) {
    item.append(element("p", "item-summary", news.summary));
  }
  if (news.tags.length > 0) {
    item.append(tagList(news.tags));
  }
  return item;
}

/**
 * Build the list of a news item's tags. The text carries the meaning, not the colour.
 * @param {string[]} tags
 * @returns {HTMLUListElement}
 */
function tagList(tags) {
  const list = element("ul", "tags");
  list.setAttribute("aria-label", "Tags");
  list.append(...tags.map((tag) => element("li", "tag", tag)));
  return list;
}

/**
 * Build one labelled checkbox for the tag filter. Its name makes it part of the URL state.
 * @param {string} tag
 * @returns {HTMLLabelElement}
 */
function tagOption(tag) {
  const box = element("input");
  box.type = "checkbox";
  box.name = PARAMS.tag;
  box.value = tag;
  const label = element("label", "chip");
  label.append(box, ` ${tag}`);
  return label;
}

/**
 * Link to a URL from the data, or show plain text if the URL isn't a web address.
 * @param {unknown} url
 * @param {string} text
 * @param {string} [className] A class for the link. Plain text never gets it.
 * @returns {HTMLElement}
 */
function linkOrText(url, text, className) {
  if (!isWebUrl(url)) {
    return element("span", undefined, text);
  }
  const link = element("a", className, text);
  link.href = url;
  return link;
}

/**
 * Create a <time> element whose machine-readable value is the original string.
 * @param {string} value A date or timestamp from the data.
 * @param {string} text What the visitor sees.
 * @param {string} [title] Shown on hover.
 * @returns {HTMLTimeElement}
 */
function timeElement(value, text, title) {
  const time = element("time", undefined, text);
  time.dateTime = value;
  if (title !== undefined) {
    time.title = title;
  }
  return time;
}

/**
 * Show a section's message in place of its data.
 * @param {"draws" | "changes" | "news" | "insights"} section
 * @param {string} message
 * @param {boolean} isError Whether to style the message as an error.
 * @returns {void}
 */
function showMessage(section, message, isError) {
  const state = byId(SECTIONS[section].state);
  state.textContent = message;
  state.classList.toggle("state-error", isError);
  // A short message needs no space held for data that isn't coming.
  state.classList.remove(LOADING_CLASS);
  state.hidden = false;
  byId(SECTIONS[section].content).hidden = true;
}

/**
 * Show a section's data and hide its message.
 * @param {"draws" | "changes" | "news" | "insights"} section
 * @returns {void}
 */
function showContent(section) {
  byId(SECTIONS[section].state).hidden = true;
  byId(SECTIONS[section].content).hidden = false;
}

/**
 * Return a top-level list from a data file.
 * @param {unknown} data The parsed file.
 * @param {string} field The list's key.
 * @param {string} file The file's name, for the error message.
 * @returns {unknown[]}
 * @throws {DataError} If the file has no such list.
 */
function listField(data, field, file) {
  const list = isRecord(data) ? data[field] : undefined;
  if (!Array.isArray(list)) {
    throw new DataError(`${file} has no "${field}" list`);
  }
  return list;
}

/**
 * Keep the records that pass a check, and log how many were dropped.
 * @param {unknown[]} records
 * @param {(record: unknown) => boolean} isValid
 * @param {string} file The file's name, for the console message.
 * @returns {object[]}
 */
function keepValid(records, isValid, file) {
  const valid = records.filter(isValid);
  const skipped = records.length - valid.length;
  if (skipped > 0) {
    console.warn(`Skipped ${skipped} malformed record(s) in ${file}`);
  }
  return valid;
}

/**
 * Check that a draw has every field the table shows.
 * @param {unknown} draw
 * @returns {boolean}
 */
function isDraw(draw) {
  return (
    isRecord(draw) &&
    isText(draw.round) &&
    parseCalendarDate(draw.date) !== null &&
    isText(draw.category) &&
    isCount(draw.invitations) &&
    isCount(draw.crs_cutoff)
  );
}

/**
 * Check that a source's status from meta.json has the fields the health check reads.
 * @param {unknown} source
 * @returns {boolean}
 */
function isSourceStatus(source) {
  return (
    isRecord(source) &&
    isText(source.id) &&
    isText(source.status) &&
    (source.last_success_at === null || parseTimestamp(source.last_success_at) !== null)
  );
}

/**
 * Check that a watched page has every field the list shows. The URL is checked when linked.
 * @param {unknown} page
 * @returns {boolean}
 */
function isPage(page) {
  return (
    isRecord(page) &&
    isText(page.name) &&
    isText(page.jurisdiction) &&
    typeof page.snippet === "string" &&
    parseTimestamp(page.last_checked_at) !== null &&
    (page.last_changed_at === null || parseTimestamp(page.last_changed_at) !== null)
  );
}

/**
 * Check that a news item has every field the list shows. The URL is checked when linked.
 * @param {unknown} news
 * @returns {boolean}
 */
function isNewsItem(news) {
  return (
    isRecord(news) &&
    isText(news.title) &&
    isText(news.source_name) &&
    isText(news.jurisdiction) &&
    parseTimestamp(news.published_at) !== null &&
    (news.summary === undefined || isText(news.summary)) &&
    Array.isArray(news.tags) &&
    news.tags.every(isText)
  );
}

/**
 * Check for a plain object, as opposed to null, an array, or a primitive.
 * @param {unknown} value
 * @returns {boolean}
 */
function isRecord(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Check for a non-empty string.
 * @param {unknown} value
 * @returns {boolean}
 */
function isText(value) {
  return typeof value === "string" && value.length > 0;
}

/**
 * Check for a whole number of zero or more.
 * @param {unknown} value
 * @returns {boolean}
 */
function isCount(value) {
  return Number.isInteger(value) && value >= 0;
}

/**
 * Check that a URL is a web address that is safe to use as a link.
 * @param {unknown} value
 * @returns {boolean}
 */
function isWebUrl(value) {
  return typeof value === "string" && WEB_URL_PATTERN.test(value);
}
