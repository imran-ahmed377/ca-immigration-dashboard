/**
 * How long the draws table and the news list are at first, and how "View more" lengthens
 * them (SPEC W2, W4). Each list starts with its 10 most recent items. "View more" adds 10
 * draws at a time, and shows all the remaining news at once.
 *
 * These are pure functions, tested in tests/js/paging.test.mjs.
 */

import { formatNumber } from "./format.js";

/** How many draws show at first, and how many more each "View more" adds (SPEC W2). */
export const DRAWS_PAGE = 10;

/** How many news items show at first (SPEC W4). */
export const NEWS_PAGE = 10;

/**
 * Work out how many items show after one more "View more".
 * @param {number} shown How many show now.
 * @param {number} total How many there are.
 * @param {number} page How many each click adds.
 * @returns {number} A page more, but never more than there are.
 */
export function nextCount(shown, total, page) {
  return Math.min(total, Math.max(0, shown) + page);
}

/**
 * Say how many items show out of how many there are, such as "Showing 10 of 460 rounds".
 * @param {number} shown
 * @param {number} total
 * @param {string} singular The noun for one item, such as "round".
 * @param {string} plural The noun for several, such as "rounds".
 * @returns {string}
 */
export function countText(shown, total, singular, plural) {
  const noun = total === 1 ? singular : plural;
  return `Showing ${formatNumber(shown)} of ${formatNumber(total)} ${noun}`;
}
