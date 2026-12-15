/**
 * Entry point for the page. Starts loading the four data files at once and fills each
 * section as soon as its own file arrives, so a slow or broken file only affects its own
 * sections (SPEC W6). draws.json fills two sections, the table and the insights, and each
 * fails on its own. The rendering itself is in render.js, and the news filter logic in
 * filters.js. This module connects the filter form to both.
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
import { NEWS_PAGE } from "./paging.js";
import {
  focusNewsItem,
  hideNewsControls,
  newsItems,
  renderDraws,
  renderInsights,
  renderLastUpdated,
  renderNewsCount,
  renderHealth,
  renderNewsList,
  renderTagOptions,
  renderWatchedPages,
  onViewMoreNews,
  showError,
  showLastUpdatedError,
} from "./render.js";

/** Folder of the data files, relative to the page, so it works under the Pages subfolder. */
const DATA_DIR = "data/";

/** Stop waiting for a data file after this long, so no section says "Loading…" forever. */
const LOAD_TIMEOUT_MS = 15_000;

/**
 * @typedef {object} View
 * @property {(data: unknown) => void} render Fills one part of the page. Throws if the data
 *   is unusable.
 * @property {() => void} fail Shows that part's error state.
 */

/**
 * @typedef {object} DataFile
 * @property {string} file The data file's name inside DATA_DIR.
 * @property {View[]} views The parts of the page filled from this file.
 */

/** @type {DataFile[]} */
const FILES = [
  {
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
  },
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
 * Fetch and parse one data file.
 * @param {string} file The file's name inside DATA_DIR.
 * @returns {Promise<unknown>} The parsed JSON.
 * @throws {Error} If the request fails, times out, or the body isn't JSON.
 */
async function loadJson(file) {
  const response = await fetch(DATA_DIR + file, {
    // Check with the server on every visit, so a returning visitor never sees stale data.
    cache: "no-cache",
    signal: timeoutSignal(),
  });
  if (!response.ok) {
    throw new Error(`${file}: HTTP ${response.status}`);
  }
  return response.json();
}

/**
 * Build a signal that cancels a request after LOAD_TIMEOUT_MS.
 * @returns {AbortSignal | undefined} Undefined in older browsers without AbortSignal.timeout,
 *   which then simply wait for the network.
 */
function timeoutSignal() {
  return typeof AbortSignal.timeout === "function"
    ? AbortSignal.timeout(LOAD_TIMEOUT_MS)
    : undefined;
}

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

/**
 * Load one data file and fill each part of the page that uses it. If the file fails, every
 * one of those parts shows its error state; if one part fails, the others still show.
 * @param {DataFile} entry
 * @returns {Promise<void>} Always resolves, because each part handles its own failure.
 */
async function loadFile(entry) {
  let data;
  try {
    data = await loadJson(entry.file);
  } catch (error) {
    console.error(`Couldn't load ${entry.file}:`, error);
    entry.views.forEach((view) => view.fail());
    return;
  }
  for (const view of entry.views) {
    try {
      view.render(data);
    } catch (error) {
      console.error(`Couldn't show ${entry.file}:`, error);
      view.fail();
    }
  }
}

// Start every request at once. Each section renders when its own file is ready.
for (const entry of FILES) {
  loadFile(entry);
}
