/**
 * Data freshness check for the warning banner (SPEC W1).
 *
 * meta.json lists every configured source with its status from the last run. A disabled
 * source is recorded as "skipped", so only sources that ran ("ok" or "error") count.
 * One of those is out of date if it never succeeded, or last succeeded more than
 * STALE_AFTER_HOURS before the visitor's current time. Comparing with the current time,
 * not with meta.json's own date, also catches a pipeline that has stopped running.
 *
 * These are pure functions, tested in tests/js/health.test.mjs.
 */

import { parseTimestamp } from "./format.js";

/** A source that last succeeded longer ago than this is out of date (SPEC W1). */
export const STALE_AFTER_HOURS = 48;

/** The status meta.json gives a source that didn't run: disabled, or left out of the run. */
export const SKIPPED = "skipped";

/** Milliseconds in one hour. */
const MS_PER_HOUR = 60 * 60 * 1000;

/**
 * @typedef {object} SourceStatus
 * @property {string} id
 * @property {string} status "ok", "error", or "skipped".
 * @property {string | null} last_success_at A timestamp, or null if it never succeeded.
 */

/**
 * @typedef {object} Health
 * @property {number} checked How many sources ran in the last update.
 * @property {string[]} stale The ids of those that are out of date.
 */

/**
 * Find the sources whose data is out of date.
 * @param {SourceStatus[]} sources The sources list from meta.json.
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {Health}
 */
export function checkHealth(sources, now) {
  const oldestFresh = now - STALE_AFTER_HOURS * MS_PER_HOUR;
  const checked = sources.filter((source) => source.status !== SKIPPED);
  const stale = checked.filter((source) => {
    const lastSuccess = parseTimestamp(source.last_success_at);
    return lastSuccess === null || lastSuccess.getTime() < oldestFresh;
  });
  return { checked: checked.length, stale: stale.map((source) => source.id) };
}

/**
 * Write the banner's warning, or nothing if every source is fresh.
 * @param {Health} health From checkHealth().
 * @returns {string | null} The warning, or null when the banner should stay hidden.
 */
export function healthMessage(health) {
  const staleCount = health.stale.length;
  if (staleCount === 0) {
    return null;
  }
  if (staleCount === health.checked) {
    return (
      `Out of date: this page hasn't updated for more than ${STALE_AFTER_HOURS} hours. ` +
      "Recent changes may be missing, so check the official sources."
    );
  }
  const verb = staleCount === 1 ? "hasn't" : "haven't";
  return (
    `Partly out of date: ${staleCount} of ${health.checked} sources ${verb} updated for ` +
    `more than ${STALE_AFTER_HOURS} hours. Some recent changes may be missing.`
  );
}
