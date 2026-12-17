/**
 * Entry point for the OINP page (oinp.html). Starts loading its data files at once through
 * loader.js, and fills each part as soon as its own file arrives, so a slow or broken file
 * only affects its own part (SPEC W6, W8).
 */

import { loadAll } from "./loader.js";
import { renderOinpDraws, showOinpDrawsError } from "./oinp-render.js";
import { META_FILE } from "./status.js";

/** @type {import("./loader.js").DataFile[]} */
const FILES = [
  META_FILE,
  {
    file: "oinp_draws.json",
    views: [{ render: renderOinpDraws, fail: showOinpDrawsError }],
  },
];

// Start every request at once. Each part renders when its own file is ready.
loadAll(FILES);
