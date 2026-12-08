/**
 * Orders and classifies the watched pages for the "Watched official pages" list (SPEC W3).
 * Every watched page is listed, so key pages such as the OINP's are always visible.
 * Pages that changed recently come first and are marked.
 *
 * These are pure functions, tested in tests/js/watches.test.mjs.
 */

import { parseTimestamp } from "./format.js";

/** A change within this many days marks a page as "Changed recently" (SPEC W3). */
export const RECENT_CHANGE_DAYS = 14;

/** Milliseconds in one day. */
const MS_PER_DAY = 24 * 60 * 60 * 1000;

/** Sort key for a page that never changed, so it comes after every page that did. */
const NEVER_CHANGED = Number.NEGATIVE_INFINITY;

/**
 * @typedef {object} WatchedPage
 * @property {string} name
 * @property {string | null} last_changed_at A timestamp, or null if no change was seen yet.
 */

/**
 * @typedef {object} PageEntry
 * @property {WatchedPage} page
 * @property {Date | null} changedAt When the page last changed, or null if it never has.
 * @property {boolean} recent Whether it changed in the last RECENT_CHANGE_DAYS days.
 */

/**
 * Order watched pages: latest change first, then pages that never changed, each by name.
 * @param {WatchedPage[]} pages The pages from watches.json.
 * @param {number} now The current time in milliseconds, as from Date.now().
 * @returns {PageEntry[]}
 */
export function orderWatchedPages(pages, now) {
  const recentSince = now - RECENT_CHANGE_DAYS * MS_PER_DAY;
  return pages
    .map((page) => {
      const changedAt = parseTimestamp(page.last_changed_at);
      const recent = changedAt !== null && changedAt.getTime() >= recentSince;
      return { page, changedAt, recent };
    })
    .sort(compareEntries);
}

/**
 * Compare two entries for orderWatchedPages.
 * @param {PageEntry} a
 * @param {PageEntry} b
 * @returns {number} Negative if a comes first, positive if b does.
 */
function compareEntries(a, b) {
  const aTime = a.changedAt?.getTime() ?? NEVER_CHANGED;
  const bTime = b.changedAt?.getTime() ?? NEVER_CHANGED;
  if (aTime !== bTime) {
    return bTime - aTime;
  }
  return a.page.name.localeCompare(b.page.name);
}
