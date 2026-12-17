/**
 * The status parts that both pages share: "Last updated" and the out-of-date banner, filled
 * from meta.json (SPEC W1), and the loading, empty and error states of each section (W6).
 * Each page has the same ids for the header and banner.
 */

import { DataError, isRecord, isText, keepValid, listField } from "./data.js";
import { byId } from "./dom.js";
import { formatDateTime, parseTimestamp } from "./format.js";
import { checkHealth, healthMessage } from "./health.js";

/** Ids of the header and banner elements. Each page must have them. */
const IDS = Object.freeze({
  lastUpdated: "last-updated",
  healthBanner: "health-banner",
  healthMessage: "health-message",
});

/** What "Last updated" says when meta.json fails. */
const LAST_UPDATED_ERROR = "unavailable";

/** Marks a section's loading message. The draws' one holds the table's space until then. */
const LOADING_CLASS = "state-loading";

/**
 * @typedef {object} Section
 * @property {string} state The id of the section's message element.
 * @property {string} content The id of the element that holds its data.
 */

/**
 * meta.json fills the header and banner the same way on every page.
 * @type {import("./loader.js").DataFile}
 */
export const META_FILE = Object.freeze({
  file: "meta.json",
  views: [
    {
      render: (data) => {
        renderLastUpdated(data);
        renderHealth(data, Date.now());
      },
      fail: showLastUpdatedError,
    },
  ],
});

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
  byId(IDS.lastUpdated).textContent = LAST_UPDATED_ERROR;
}

/**
 * Show a section's message in place of its data.
 * @param {Section} section
 * @param {string} message
 * @param {boolean} isError Whether to style the message as an error.
 * @returns {void}
 */
export function showMessage(section, message, isError) {
  const state = byId(section.state);
  state.textContent = message;
  state.classList.toggle("state-error", isError);
  // A short message needs no space held for data that isn't coming.
  state.classList.remove(LOADING_CLASS);
  state.hidden = false;
  byId(section.content).hidden = true;
}

/**
 * Show a section's data and hide its message.
 * @param {Section} section
 * @returns {void}
 */
export function showContent(section) {
  byId(section.state).hidden = true;
  byId(section.content).hidden = false;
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
