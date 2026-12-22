/**
 * Entry point for the Express Entry page (index.html). Starts loading its four data files
 * at once through loader.js, and fills each section as soon as its own file arrives, so a
 * slow or broken file only affects its own sections (SPEC W6). draws.json fills two
 * sections, the table and the insights, and each fails on its own. The rendering itself is
 * in render.js, and the news filter logic in filters.js. This module connects the filter
 * form to both, and makes the header's "Copy link" button work (share.js).
 */

import {
  availableTags,
  filtersToSearch,
  isFiltered,
  jurisdictionChoices,
  matchesFilters,
  parseFilters,
  readFilters,
  writeFilters,
} from "./filters.js";
import { loadAll } from "./loader.js";
import { NEWS_PAGE } from "./paging.js";
import {
  focusNewsItem,
  hideNewsControls,
  newsItems,
  renderDraws,
  renderInsights,
  renderNewsCount,
  renderNewsList,
  renderTagOptions,
  renderWatchedPages,
  onViewMoreNews,
  showError,
} from "./render.js";
import { setUpCopyLink } from "./share.js";
import { META_FILE } from "./status.js";

/** @type {import("./loader.js").DataFile[]} */
const FILES = [
  META_FILE,
  {
    file: "draws.json",
    views: [
      { render: renderDraws, fail: () => showError("draws") },
      { render: (data) => renderInsights(data, Date.now()), fail: () => showError("insights") },
    ],
  },
  {
    file: "watches.json",
    views: [
      { render: (data) => renderWatchedPages(data, Date.now()), fail: () => showError("changes") },
    ],
  },
  {
    file: "news.json",
    views: [
      {
        render: showNews,
        fail: () => {
          showError("news");
          hideNewsControls();
        },
      },
    ],
  },
];

/**
 * Show the news and set up its filters, starting from the filters in the URL (SPEC W4).
 * @param {unknown} data The parsed news.json.
 * @returns {void}
 * @throws {DataError} If news.json has no items list.
 */
function showNews(data) {
  const items = newsItems(data);
  if (items.length === 0) {
    renderNewsList(items, false, NEWS_PAGE);
    hideNewsControls();
    return;
  }
  const tags = availableTags(items);
  renderTagOptions(tags);
  const form = filterForm();
  const allowed = { jurisdictions: jurisdictionChoices(form), tags };
  writeFilters(form, parseFilters(window.location.search, allowed));
  // "View more" shows every matching item. A new filter starts again from the first 10.
  let expanded = false;
  // Any change to a radio button, checkbox, or the search box filters again at once.
  form.addEventListener("input", () => {
    expanded = false;
    applyFilters(form, items, expanded);
  });
  // Enter in the search box would submit the form, which the CSP forbids (form-action 'none').
  form.addEventListener("submit", (event) => event.preventDefault());
  onViewMoreNews(() => {
    expanded = true;
    applyFilters(form, items, expanded);
    // The button is now hidden, so focus moves to the first item it revealed.
    focusNewsItem(NEWS_PAGE);
  });
  applyFilters(form, items, expanded);
}

/**
 * Filter the news by the form's values, show the result, and record the filters in the URL.
 * @param {HTMLFormElement} form The news filter form.
 * @param {object[]} items Every item from newsItems().
 * @param {boolean} expanded Whether "View more" was pressed, which shows every match.
 * @returns {void}
 */
function applyFilters(form, items, expanded) {
  const filters = readFilters(form);
  const matching = items.filter((item) => matchesFilters(item, filters));
  const limit = expanded ? matching.length : NEWS_PAGE;
  renderNewsList(matching, isFiltered(filters), limit);
  renderNewsCount(Math.min(limit, matching.length), matching.length);
  // replaceState, not pushState: otherwise every keystroke would add a step to Back.
  const url = new URL(window.location.href);
  url.search = filtersToSearch(filters);
  window.history.replaceState(null, "", url);
}

/**
 * Find the news filter form.
 * @returns {HTMLFormElement}
 * @throws {Error} If index.html has no such form.
 */
function filterForm() {
  const form = document.getElementById("news-filters");
  if (!(form instanceof HTMLFormElement)) {
    throw new Error('index.html has no form with id "news-filters"');
  }
  return form;
}

// Start every request at once. Each section renders when its own file is ready.
loadAll(FILES);

// The "Copy link" button needs no data, so it works straight away.
setUpCopyLink();
