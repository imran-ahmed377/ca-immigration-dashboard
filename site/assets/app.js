/**
 * Entry point for the page. Starts loading the four data files at once and fills each
 * section as soon as its own file arrives, so a slow or broken file only affects its own
 * section (SPEC W6). The rendering itself is in render.js.
 */

import {
  newsItems,
  renderChanges,
  renderDraws,
  renderLastUpdated,
  renderNewsList,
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
  { file: "meta.json", render: renderLastUpdated, fail: showLastUpdatedError },
  { file: "draws.json", render: renderDraws, fail: () => showError("draws") },
  {
    file: "watches.json",
    render: (data) => renderChanges(data, Date.now()),
    fail: () => showError("changes"),
  },
  {
    file: "news.json",
    render: (data) => renderNewsList(newsItems(data)),
    fail: () => showError("news"),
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
