/**
 * Loads a page's data files, all at once, and fills each part of the page as soon as its own
 * file arrives. A slow or broken file only affects the parts that use it, and one part that
 * can't show its data doesn't stop the others (SPEC W6). Both pages use it.
 */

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

/**
 * Start loading every file at once. Each one fills its views when it is ready.
 * @param {DataFile[]} files
 * @returns {void}
 */
export function loadAll(files) {
  for (const entry of files) {
    loadFile(entry);
  }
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
