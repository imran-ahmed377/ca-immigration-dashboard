/**
 * Entry point for the OINP page (oinp.html). Starts loading its data files at once through
 * loader.js, and fills each part as soon as its own file arrives, so a slow or broken file
 * only affects its own part (SPEC W6, W8). oinp_draws.json fills two sections, the table and
 * the insights (W9), and each fails on its own. It also makes the header's "Copy link"
 * button work (share.js).
 */

import { loadAll } from "./loader.js";
import {
  renderOinpDraws,
  renderOinpInsights,
  showOinpDrawsError,
  showOinpInsightsError,
} from "./oinp-render.js";
import { setUpCopyLink } from "./share.js";
import { META_FILE } from "./status.js";

/** @type {import("./loader.js").DataFile[]} */
const FILES = [
  META_FILE,
  {
    file: "oinp_draws.json",
    views: [
      { render: renderOinpDraws, fail: showOinpDrawsError },
      { render: (data) => renderOinpInsights(data, Date.now()), fail: showOinpInsightsError },
    ],
  },
];

// Start every request at once. Each part renders when its own file is ready.
loadAll(FILES);

// The "Copy link" button needs no data, so it works straight away.
setUpCopyLink();
