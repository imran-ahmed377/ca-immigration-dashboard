/**
 * Unit tests for site/assets/share.js, run by Node's built-in test runner. The clipboard is
 * a stand-in, so no test touches a real one.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { MESSAGES, copyText, shareableUrl } from "../../site/assets/share.js";

test("the shared address keeps the page and its filters, without the fragment", () => {
  const base = "https://example.org/ca-immigration-dashboard/";
  assert.equal(shareableUrl(`${base}oinp.html`), `${base}oinp.html`);
  assert.equal(
    shareableUrl(`${base}?jurisdiction=ontario&tag=oinp&q=draw#content`),
    `${base}?jurisdiction=ontario&tag=oinp&q=draw`,
  );
  assert.equal(shareableUrl(`${base}#news`), base);
});

test("copying hands the text to the clipboard and reports success", async () => {
  const copied = [];
  const clipboard = { writeText: async (/** @type {string} */ text) => copied.push(text) };
  assert.equal(await copyText("https://example.org/", clipboard), true);
  assert.deepEqual(copied, ["https://example.org/"]);
});

test("copying reports failure when the browser refuses or has no clipboard", async () => {
  const refusing = {
    writeText: async () => {
      throw new Error("NotAllowedError");
    },
  };
  assert.equal(await copyText("https://example.org/", refusing), false);
  assert.equal(await copyText("https://example.org/", undefined), false);
  assert.equal(await copyText("https://example.org/", {}), false);
});

test("the status messages say what happened and what to do instead", () => {
  assert.equal(MESSAGES.copied, "Link copied");
  assert.match(MESSAGES.failed, /address bar/);
});
