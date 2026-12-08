/**
 * Entry point for the page. Starts loading the four data files at once and fills each
 * section as soon as its own file arrives, so a slow or broken file only affects its own
 * section (SPEC W6). The rendering itself is in render.js, and the news filter logic in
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
import {
  hideNewsControls,
  newsItems,
  renderDraws,
  renderLastUpdated,
  renderNewsCount,
  renderHealth,
  renderNewsList,
  renderTagOptions,
  renderWatchedPages,
  showError,
  showLastUpdatedError,
} from "./render.js";

/** Folder of the data files, relative to the page, so it works under the Pages subfolder. */
const DATA_DIR = "data/";

/** Stop waiting for a data file after this long, so no section says "Loading…" forever. */
const LOAD_TIMEOUT_MS = 15_000;

/**
 * @typedef {object} Section
 * @property {string} file The data file's name inside DATA_DIR.
 * @property {(data: unknown) => void} render Fills the section. Throws if the data is unusable.
 * @property {() => void} fail Shows the section's error state.
 */

/** @type {Section[]} */
const SECTIONS = [
  {
    file: "meta.json",
    render: (data) => {
      renderLastUpdated(data);
      renderHealth(data, Date.now());
    },
    fail: showLastUpdatedError,
  },
  { file: "draws.json", render: renderDraws, fail: () => showError("draws") },
  {
    file: "watches.json",
    render: (data) => renderWatchedPages(data, Date.now()),
    fail: () => showError("changes"),
  },
  {
    file: "news.json",
    render: showNews,
    fail: () => {
      showError("news");
      hideNewsControls();
    },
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
    renderNewsList(items, false);
    hideNewsControls();
    return;
  }
  const tags = availableTags(items);
  renderTagOptions(tags);
  const form = filterForm();
  const allowed = { jurisdictions: jurisdictionChoices(form), tags };
  writeFilters(form, parseFilters(window.location.search, allowed));
  // Any change to a radio button, checkbox, or the search box filters again at once.
  form.addEventListener("input", () => applyFilters(form, items));
  // Enter in the search box would submit the form, which the CSP forbids (form-action 'none').
  form.addEventListener("submit", (event) => event.preventDefault());
  applyFilters(form, items);
}

/**
 * Filter the news by the form's values, show the result, and record the filters in the URL.
 * @param {HTMLFormElement} form The news filter form.
 * @param {object[]} items Every item from newsItems().
 * @returns {void}
 */
function applyFilters(form, items) {
  const filters = readFilters(form);
  const shown = items.filter((item) => matchesFilters(item, filters));
  renderNewsList(shown, isFiltered(filters));
  renderNewsCount(shown.length, items.length);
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
 * Load one section's file and render it, or show the section's error state.
 * @param {Section} section
 * @returns {Promise<void>} Always resolves, because each section handles its own failure.
 */
async function loadSection(section) {
  try {
    section.render(await loadJson(section.file));
  } catch (error) {
    console.error(`Couldn't show ${section.file}:`, error);
    section.fail();
  }
}

// Start every request at once. Each section renders when its own file is ready.
for (const section of SECTIONS) {
  loadSection(section);
}
