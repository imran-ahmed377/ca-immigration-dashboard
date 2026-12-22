/**
 * The "Copy link" button in the corner of both pages' header (SPEC W10). It copies the
 * page's address, with any news filters in its query string, so a visitor can paste it into
 * a message. A status line under the button says whether it worked; screen readers hear it
 * too, because it is a live region.
 *
 * shareableUrl and copyText are pure enough to test in tests/js/share.test.mjs. Only
 * setUpCopyLink touches the page, and only when an entry module calls it.
 */

import { byId } from "./dom.js";

/** Ids of the button and its status line. Each must exist in index.html and oinp.html. */
const IDS = Object.freeze({
  button: "copy-link",
  status: "copy-link-status",
});

/** What the status line says after a press. */
export const MESSAGES = Object.freeze({
  copied: "Link copied",
  failed: "Couldn't copy. Copy the address from the address bar instead.",
});

/** How long the status line stays, in milliseconds: long enough to read the longer one. */
const STATUS_TIME = 4000;

/** The class that keeps the button's room, unseen, until it works. */
const PENDING_CLASS = "is-pending";

/**
 * @typedef {object} Writer Something text can be copied to, such as navigator.clipboard.
 * @property {(text: string) => Promise<void>} [writeText]
 */

/**
 * Choose the address to share: the page's own, query string included, without a fragment
 * such as "#content", which only says where on the page the visitor was.
 * @param {string} href The page's address, as from location.href.
 * @returns {string}
 */
export function shareableUrl(href) {
  const url = new URL(href);
  url.hash = "";
  return url.href;
}

/**
 * Copy text to the clipboard. Browsers allow it only on a secure page (https, or this
 * computer) and after a press, and some refuse it all the same.
 * @param {string} text
 * @param {Writer | undefined} clipboard Such as navigator.clipboard, which is missing where
 *   the browser offers no clipboard.
 * @returns {Promise<boolean>} Whether the text was copied.
 */
export async function copyText(text, clipboard) {
  if (typeof clipboard?.writeText !== "function") {
    return false;
  }
  try {
    await clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

/**
 * Make the "Copy link" button work, and show it. Until then it keeps its room unseen, so
 * the header doesn't move when it appears, and a page without JavaScript shows no button
 * that does nothing.
 * @returns {void}
 */
export function setUpCopyLink() {
  const button = byId(IDS.button);
  const status = byId(IDS.status);
  let timer = 0;
  button.addEventListener("click", async () => {
    const copied = await copyText(shareableUrl(window.location.href), navigator.clipboard);
    status.textContent = copied ? MESSAGES.copied : MESSAGES.failed;
    window.clearTimeout(timer);
    timer = window.setTimeout(() => {
      status.textContent = "";
    }, STATUS_TIME);
  });
  button.classList.remove(PENDING_CLASS);
}
