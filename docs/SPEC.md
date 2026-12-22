# Product Specification: Canada Immigration Dashboard

Status: v1, released as 1.0.0; Milestone 6 (OINP draws) in progress · Owner: <IMRAN AHMED> · Last updated: 2026-12-22

## 1. Overview
Canadian immigration rules, draws, and provincial programs change often, and the
information is scattered across many government pages. This project builds a free,
automatically updated website that gathers official updates in one place, shows
what changed and when, and links back to the official source for every item.

## 2. Goals and non-goals

### Goals (v1)
- G1: Show the latest IRCC news releases and Government of Canada immigration news.
- G2: Show Express Entry draw results (round, date, category, invitations, CRS cut-off).
- G3: Detect and highlight when key official pages change (e.g., OINP updates, high-wage occupations list).
- G4: Update automatically once a day with no manual work.
- G5: Cost $0 to run (GitHub Actions + GitHub Pages only).
- G6 (added after 1.0.0): Show OINP draws (date, streams, invitations, score cut-offs) since May 2021.

### Non-goals (v1)
- Not legal or immigration advice. No eligibility verdicts, no CRS calculator.
- No user accounts, backend server, or database.
- No republishing of full articles from news sites.
- No scraping of sites whose terms or robots.txt forbid it.

## 3. Users
- Primary: temporary residents in Canada (students, graduates, workers) tracking PR pathways.
- Secondary: anyone following Canadian immigration policy.

Users mainly need answers to "What changed recently?", "When was the last draw and what was the cut-off?", and "Where is the official source?"

## 4. Functional requirements (v1)

### 4.1 Data collection

**F1: News feeds.** Fetch the Atom/RSS feeds listed in `config/sources.yaml` with `type: feed`. Each entry becomes a NewsItem (§5.1).
- `published_at` is the entry's published date, or its updated date if it has none.
- An entry is skipped, with a logged warning, if it has neither date, no `http(s)` link, or no title.
- If a response isn't RSS or Atom, or none of its entries can be used, the source fails (P4).

**F2: Express Entry draws.** Fetch IRCC's Express Entry rounds JSON (`type: ee_draws`). Each round becomes a Draw (§5.2). Field mapping is documented in `docs/DATA_SOURCES.md`.
- The file is undocumented, so one unexpected value fails the whole source, and the stored draws stay as they were (P4).
- Unexpected values include a missing field, a malformed number, date, or round number, and a round number that appears twice.

**F3: Page change watch.** For each `type: page_watch` source:
1. Fetch the page and remove every element matching `ignore_selectors`, anywhere on the page.
2. Extract the text of every element matching `selector` (default `main`), in page order. Text inside `<script>` and `<style>`, and comments, is not text.
3. Normalize whitespace and hash the text with SHA-256.

If nothing matches `selector`, or what matches has no text, the source fails (P4). An empty page would otherwise look unchanged on every run.

A different hash from the previous run means the page changed (§5.3). The first run records a baseline and does not count as a change.

**F4: Tagging.** Assign tags to NewsItems using keyword rules in `config/sources.yaml` under `tagging`. Matching is case-insensitive, whole-word, and runs on title + summary. The tag vocabulary is fixed by the config, and an item may have zero or more tags.
- Whole-word means a keyword can't touch a letter, digit, or underscore on either side, so "CRS" doesn't match "CRSX".
- Title and summary are searched separately, so a phrase can't match across the two. Spaces in a phrase match any whitespace.
- Tags are listed in config order.

**F5: OINP draws.** Read Ontario's yearly "Ontario Immigrant Nominee Program Updates" pages (`type: oinp_draws`), one per year from the source's `first_year` to the current year (UTC). The source's `url` holds `{year}` where each page's year goes. Each draw announced on a page becomes an OinpDraw (§5.5). The wording the pages use is recorded in `docs/DATA_SOURCES.md`.
- A section is a heading (`h2` to `h4`) and what follows it, up to the next heading. A section is a draw when it says "On <Month D, YYYY>, we issued …".
- The draw's invitations are the sum of every "N invitations to apply" in the sentences that issue invitations, because one announcement can give a number per stream. With no number, the draw has none.
- Streams are recognized by name (§5.5). Each sentence with a "score of N" that says who received an invitation gives a cut-off for the stream it names, or for the draw's only stream when it names none. "TEER a–b", or "Candidates in X with a score", names the group the cut-off applies to.
- A section that gives only scores belongs to the draw just above it.
- The page must have one `<main>` whose `h1` names its year; ontario.ca sometimes answers with a bot check instead. That, a section that reports invitations in unknown wording, a draw without a known stream or a date in the page's year, a score that names no stream in a draw with several, or a number out of range fails the whole source, and the stored OINP draws stay as they were (P4).
- While this year's page doesn't exist (HTTP 404 or 410), the year has no draws. A missing page for an earlier year fails the source.
- Only one `oinp_draws` source can be configured.
- The draws before `first_year` come from a JSON file in the repository, named by the source's optional `history` key (a path from the repository root), because the yearly pages of 2022–2024 refuse automated requests (`docs/DATA_SOURCES.md`). The file is a JSON object that lists its draws under `draws`, beside an `about` note on where they came from. Each draw has exactly `date`, `title`, `invitations`, `streams` and `cutoffs`, with the limits of §5.5, and a date before `first_year`; a cut-off's stream must be one of its draw's streams. Each becomes an OinpDraw whose `url` is its year's updates page and whose `id` is made as in §5.5. A history file that can't be read, or any draw in it that breaks these rules, fails the whole source before any page is downloaded.

### 4.2 Pipeline behaviour

**P1: CLI.**

```
python -m tracker [--source ID ...] [--dry-run] [--log-level {DEBUG,INFO,WARNING,ERROR}]
```
- `--source` limits the run to the given source IDs (repeatable). Other sources are recorded as `skipped` and keep their data. An unknown ID is bad usage.
- `--dry-run` fetches, parses, and validates, but writes nothing.
- Paths (`config/sources.yaml`, `schemas/`, `site/data/`) are relative to the current folder, so run the pipeline from the repository root.
- `run_id` in `meta.json` comes from the `GITHUB_RUN_ID` environment variable, or is `"local"`.

**P2: Merge and dedupe.** Load the existing `site/data/*.json` first, merge new records into it, then write it back.
- News is deduplicated by `id` (§5.1). The first-seen record is kept, and tags from a later duplicate are merged into it.
- Draws are deduplicated by `round`. Values from the newest fetch win.
- OINP draws are not merged: each successful run of the `oinp_draws` source replaces them all (§5.5).

**P3: Retention.** Keep news items from the last 365 days, with a maximum of 1,000 items, dropping the oldest first. Keep all draws, Express Entry and OINP.

**P4: Failure isolation.** Each source runs inside its own error boundary. A failing source:
- is logged with the reason,
- is recorded in `meta.json` with `status: "error"`,
- leaves that source's previously stored data unchanged,
- never stops other sources from running.

**P5: Validation.** Every output file is validated against its JSON Schema in `schemas/` before it is written. Invalid output is not written, and the run fails.

**P6: Atomic, deterministic writes.** Write to a temp file, then rename it into place. Use UTF-8, 2-space indent, sorted keys, and a trailing newline.

**P7: Politeness.**
- User-Agent comes from config and includes the repo URL.
- Timeout is 20 s.
- Up to 2 retries with exponential backoff on timeouts and 5xx responses. No retries on 4xx.
- At most 1 request per second per host.

**P8: Exit codes.**
- `0`: at least one source succeeded and all files validated.
- `1`: no source succeeded (every selected source failed or was skipped), or validation failed.
- `2`: bad CLI usage or invalid config.

### 4.3 Website (`site/index.html` and `site/oinp.html`)
The Express Entry page (`index.html`, W1–W7) is the home page. The OINP page (`oinp.html`, W8–W9) has the same header, banner and footer, so W1, W5, W6 and W10 apply to both.

**W1: Status header.** Shows "Last updated" in the visitor's local time, with the ISO timestamp in a `title` attribute. Shows a warning banner if any enabled source's `last_success_at` is older than 48 hours. In `meta.json` a disabled source has status `skipped`, so the page checks only sources with status `ok` or `error`. A source that never succeeded (`last_success_at` is `null`) counts as out of date. Age is measured from the visitor's current time, so the banner also appears when the whole pipeline has stopped running.

**W2: Express Entry draws.** A table of the 10 most recent draws (round, date, category, invitations, CRS cut-off), with a link to IRCC's official rounds page. Below it, a count ("Showing 10 of 460 rounds") and a "View more" button that adds the next 10 draws each time it is pressed. The button disappears once every draw shows. On phones every value stays visible without scrolling sideways: each draw shows as a small card row (round and date, category, invitations, and the CRS cut-off on the right).

**W3: Watched pages.** Every watched page, so key official pages such as the OINP's are always visible. Each shows the page name (linked), its jurisdiction, when it last changed (or that no change has been detected yet), when it was last checked, and its opening text (`snippet`), quoted from the page. A page that changed in the last 14 days is marked "Changed recently" in words, not only by colour. Order: latest change first, then pages that never changed, each by name.

**W4: News list.** Newest first. Each item shows title (linked), source, date, the source's short summary (when there is one), and tags. Filters:
- jurisdiction (All / Federal / Ontario),
- tag (multi-select; an item matches if it has any selected tag),
- free-text search over title + summary (an item matches if it contains every word; case and accents are ignored).

All filters apply together. The list shows the 10 newest matching items, and a "View more" button below it shows all the rest. A count says how many items show out of those that match ("Showing 10 of 68 news items"). Changing any filter goes back to the first 10. Filter state lives in the URL query string so filtered views are shareable: `jurisdiction=<id>`, `tag=<tag>` once per selected tag, and `q=<text>`. Default values are left out, so the unfiltered page has no query string. Values the page doesn't offer, such as a tag no item has, are ignored.

**W5: Disclaimer and attribution.** A visible footer note: "Not legal advice. Always confirm on the official source." Also lists the data sources with links.

**W6: States.** Every section has loading, empty, and error states. A failed JSON load shows a friendly message, not a blank page.

**W7: Express Entry insights.** Worked out in the browser from `draws.json`, below the draws table:
- four figures: invitations and rounds so far this year, each compared with the same dates last year; days since the last round; and the average days between draw days over the last 12 months;
- the CRS cut-offs of one program over time, as a line. The visitor picks the program (CEC, PNP, French-language proficiency, or General) and the period (the last 2 years, or all years). A choice with no rounds says so, with the date of the program's latest round;
- invitations per year since 2015, as columns split into five program groups: General (all programs), Canadian Experience Class, Provincial Nominee Program, Other targeted rounds, and French-language proficiency;
- the last 12 months by program, largest number of invitations first, with each program's number of rounds.

Program names are grouped by keyword, with IRCC's version labels removed, and an unknown name counts as an "Other targeted round". Every chart has a one-sentence summary and a "Show as table" view with all its values, so neither colour nor a tooltip is the only way to read it. The chart choices are not kept in the URL.

**W8: OINP page.** A second page, `oinp.html`, for the OINP draws in `oinp_draws.json` (§5.5).
- Under the header of both pages, a switch of two links, "Express Entry" and "OINP", leads to each page and marks the current one (`aria-current="page"`).
- A table of the 10 most recent draws: the date, the draw's title linked to its announcement on ontario.ca, the invitations, and each stream with the lowest score invited, and its group (such as "TEER 0–3") when it has one. Where the announcement gives no number or no score, the table says "Not published". Draws on the same day are in ID order, as stored.
- Below it, a count ("Showing 10 of 203 draws") and a "View more" button that adds the next 10 draws each time, as in W2.
- A "See all" link goes to the yearly updates page of the newest draw, or to the main OINP page until the draws load.
- From 2025 each row is one announcement, which can cover several streams. Before 2025 each row is one stream's part of a draw, as on Ontario's invitations page (F5), and the intro says so.
- On phones every value stays visible without scrolling sideways: each draw shows as a card (date and invitations, then the title, then the streams and scores).

**W9: OINP insights.** Worked out in the browser from `oinp_draws.json`, below the OINP draws table, like W7:
- four figures: invitations and draws so far this year, each compared with the same dates last year; days since the last draw, with its date and type; and the average days between draw days over the last 12 months. When the totals leave out draws whose announcement gave no number of invitations, a note under the figures says how many;
- the lowest score and the invitations of one stream on each draw day, as two panels on one axis: a line of lowest scores above columns of invitations, never two scales on one plot. The visitor picks the stream (the seven in §5.5); Foreign Worker is shown first.
  - Every draw day that included the stream takes the same width, and a divider and a label mark each year (labels that would overlap are left out, the latest kept).
  - Each point is the stream's lowest cut-off that day. A day without one has no point, and the line runs on to the next.
  - Each column is the invitations of that day's draws that included the stream: those of draws for this stream only in its draw type's colour, and above them, in grey, those of draws that also covered other streams, whose one number can't be split between streams. A legend names the two when the stream has both.
  - One tooltip per day gives the lowest score (or that none was published), both kinds of invitations, the number of draws, the day's highest cut-off, and how many draws gave no number.
  - The summary gives the draw days, the invitations and how many of them were shared, the range of lowest scores and the latest, and how many draws the totals leave out.
  - The table lists every draw that included the stream, newest first: date, title, the stream's cut-offs (each with its group, if any), invitations, and the draw's other streams.
  - A stream with one draw day so far shows a sentence instead of the chart, and one with none says so;
- invitations per year, as columns split by draw type, from the year of the first draw to this year, which is labelled "so far". Each column's tooltip gives its total and number of draws. The summary gives the total, the busiest year, and how many draws the totals leave out;
- the last 12 months by draw type, largest number of invitations first, with each type's number of draws.

Since 2025 Ontario gives one number of invitations per draw, even when a draw covers several streams, so invitations are counted by draw type, never split between streams; a stream's own chart keeps shared draws apart, as above. A draw's type is the family of its first stream: Employer Job Offer (Foreign Worker, International Student, In-Demand Skills), Masters and PhD Graduate, Ontario Workforce Priority, or Entrepreneur. An unknown stream counts as "Other streams". A draw with no number counts as a draw but adds nothing to a total. As in W7, every chart has a one-sentence summary and a "Show as table" view, and the stream choice is not kept in the URL.

**W10: Copy link.** A "Copy link" button in the top-right corner of both pages' header copies the page's address to the clipboard, so a visitor can share the page.
- The address keeps its query string, so the news filters (W4) go with it, and drops any fragment such as `#content`.
- A status line under the button says "Link copied", or, when the browser refuses, that the address can be copied from the address bar instead. It is a live region, so screen readers announce it, and it clears after 4 seconds. It never moves the page.
- On phones the button shows a link icon, with "Copy link" as its accessible name; from 48rem up it shows the words too.
- Until the page's script runs, the button keeps its room but can't be seen or used, so the header doesn't move when it appears, and a page without JavaScript has no button that does nothing.

### 4.4 Automation

**A1: Update workflow** (`.github/workflows/update.yml`).
- Runs once a day on a schedule (10:23 UTC), and manually via `workflow_dispatch`.
- Runs the pipeline and commits `site/data/` only if something changed.
- Deploys `site/` to GitHub Pages.

**A2: CI workflow** (`.github/workflows/ci.yml`). Runs ruff, mypy, and pytest on every push and pull request.

## 5. Data contracts
All timestamps are ISO 8601 UTC with a `Z` suffix. Dates without a time use `YYYY-MM-DD`. Every file has a top-level `generated_at`: the time of the run that last changed the file's content. In `meta.json` it is always the time of the latest run. Schemas live in `schemas/<file>.schema.json` and must match this section exactly.

### 5.1 `site/data/news.json`
```json
{
  "generated_at": "2026-10-19T22:00:00Z",
  "items": [
    {
      "id": "3f9a1c2b7d4e5f60",
      "source_id": "ircc_news",
      "source_name": "IRCC news releases",
      "jurisdiction": "federal",
      "title": "Canada refocusing Express Entry on top talent...",
      "url": "https://www.canada.ca/en/immigration-refugees-citizenship/news/...",
      "published_at": "2026-10-16T14:00:00Z",
      "first_seen_at": "2026-10-16T16:17:00Z",
      "summary": "Optional. Source-provided summary, max 300 chars.",
      "tags": ["express-entry"]
    }
  ]
}
```
- `id`: first 16 hex characters of SHA-256 of the canonical URL. To canonicalize:
  - lowercase the scheme and host,
  - drop the fragment,
  - drop `utm_*` query params,
  - drop any trailing slash.
- `jurisdiction`: `"federal"` or `"ontario"` in v1. Extend as sources are added.
- `summary`: optional. Leave the field out when the source has none. Strip HTML and truncate to 300 chars on a word boundary. A shortened summary ends with "…", which counts towards the 300.
- Items are sorted by `published_at` descending, then `id`.

### 5.2 `site/data/draws.json`
```json
{
  "generated_at": "2026-10-19T22:00:00Z",
  "source_url": "https://www.canada.ca/content/dam/ircc/documents/json/ee_rounds_123_en.json",
  "draws": [
    {
      "round": "450",
      "date": "2026-10-16",
      "category": "French-language proficiency 2026-Version 2",
      "invitations": 5000,
      "crs_cutoff": 435
    }
  ]
}
```
`round` is text, because two early rounds are numbered `91a` and `91b`. Draws are sorted by the number in `round` descending, then by letter suffix descending (`92`, `91b`, `91a`, `90`). `invitations` and `crs_cutoff` are integers; parse thousands separators.

### 5.3 `site/data/watches.json`
```json
{
  "generated_at": "2026-10-19T22:00:00Z",
  "pages": [
    {
      "id": "oinp_updates",
      "name": "OINP program updates",
      "url": "https://www.ontario.ca/...",
      "jurisdiction": "ontario",
      "content_hash": "sha256 hex",
      "last_checked_at": "2026-10-19T22:00:00Z",
      "last_changed_at": "2026-10-16T08:00:00Z",
      "changed_in_last_run": false,
      "snippet": "Start of the extracted text, for context."
    }
  ]
}
```
`last_changed_at` is `null` until the first real change after the baseline. Pages are sorted by `id`. `snippet` is at most 280 characters, cut at a word boundary, and ends with "…" when shortened.

### 5.4 `site/data/meta.json`
```json
{
  "generated_at": "2026-10-19T22:00:00Z",
  "run_id": "GitHub run ID, or 'local'",
  "sources": [
    {
      "id": "ee_draws",
      "status": "ok",
      "items_fetched": 62,
      "new_items": 1,
      "error": null,
      "last_success_at": "2026-10-19T22:00:00Z"
    }
  ]
}
```
- `status` is one of `"ok"`, `"error"`, or `"skipped"` (disabled or filtered out).
- On error or skip, carry `last_success_at` forward from the previous `meta.json`. It is `null` if the source has never succeeded.
- `items_fetched` counts the records the source returned this run. A watched page counts as 1.
- `new_items` counts what this run added to the site:
  - news items that weren't stored before and survived retention (P3), credited to the first source in config order if two sources return the same item,
  - draws whose round wasn't stored before,
  - OINP draws whose `id` wasn't stored before,
  - 1 for a watched page that changed.
- `error` is the failure's message. For an unexpected error (a bug), it is only `Unexpected error (<type>)`, and the details go to the log.
- `sources` lists the configured sources in config order. When a source is removed from the config, its watched page is dropped from `watches.json`, while its news and draws stay until retention removes them. Without an `oinp_draws` source, `oinp_draws.json` is not written, so it keeps its last content.

### 5.5 `site/data/oinp_draws.json`
```json
{
  "generated_at": "2026-12-17T10:23:00Z",
  "draws": [
    {
      "id": "2026-12-01-ontario-workforce-priority-stream-general-draw",
      "date": "2026-12-01",
      "title": "Ontario Workforce Priority Stream: General draw",
      "url": "https://www.ontario.ca/page/2026-ontario-immigrant-nominee-program-updates#dec1-2",
      "invitations": 1798,
      "streams": ["workforce-priority"],
      "cutoffs": [
        {"stream": "workforce-priority", "score": 97, "group": "TEER 0–3"}
      ]
    }
  ]
}
```
- `id`: the date, then the title in lowercase with each run of other characters replaced by `-`, cut to 80 characters. A repeat on the same page, or in the history file (F5), gets `-2`, `-3`, and so on.
- `title`: the section's heading without a leading date such as "December 1: ", at most 200 characters. A draw from the history file keeps its own title, such as "Employer Job Offer: Foreign Worker stream: Targeted draw for skilled trades occupations".
- `url`: the yearly page, with the heading's anchor when it has one. A draw from the history file links to its year's page, without an anchor.
- `invitations`: an integer, or `null` when the announcement gives no number.
- `streams`: stream IDs in the order the announcement names them, then any stream that only a cut-off names. At least one.

  | ID | Stream |
  |---|---|
  | `foreign-worker` | Employer Job Offer: Foreign Worker |
  | `international-student` | Employer Job Offer: International Student |
  | `in-demand-skills` | Employer Job Offer: In-Demand Skills |
  | `masters-graduate` | Masters Graduate |
  | `phd-graduate` | PhD Graduate |
  | `workforce-priority` | Ontario Workforce Priority |
  | `entrepreneur` | Entrepreneur |

- `cutoffs`: the lowest score invited, per stream and group, in the order the announcement gives them, without repeats. Empty when it gives none. `score` is 0 to 1,200. `group` (at most 80 characters) is left out when the whole stream shares one cut-off.
- Draws are sorted by `date` descending, then `id`.
- A draw from the history file names one stream, because Ontario's invitations page lists each stream's part of a draw as its own row.
- The file is not merged (P2): a successful run replaces every draw, because the yearly pages and the history file hold the whole history and Ontario sometimes edits an announcement. The file is written only while an `oinp_draws` source is configured.

## 6. Non-functional requirements
- **Reliability:** One broken source never breaks the site (P4).
- **Performance:**
  - no third-party JS or CDNs,
  - total JSON under 1 MB,
  - page interactive in under 2 s on a mid-range phone over 4G.
- **Accessibility:**
  - WCAG 2.1 AA contrast and semantic HTML,
  - every control has a label,
  - fully keyboard navigable,
  - usable at 360 px width.
- **Security:**
  - external text rendered only via `textContent`,
  - secrets only in GitHub Actions secrets,
  - least-privilege workflow permissions.
- **Maintainability:**
  - adding a feed or watched page needs only config + docs, no code,
  - code style per `.claude/rules/`,
  - test coverage of `src/tracker/` at 80% or higher.

## 7. v1 release acceptance criteria
- [x] All Milestone 0–5 tasks in `docs/TASKS.md` are checked.
- [x] A scheduled run on GitHub succeeded at least twice in a row and deployed the site.
- [x] Disabling the network for one source (simulated in tests) still produces a valid site.
- [x] README explains setup, local development, and deployment from scratch.

Lighthouse and PageSpeed scores are not requirements (decision D24 in `docs/ARCHITECTURE.md`). The accessibility requirements in §6 still apply.

## 8. Future work
See the "Backlog (v2)" section of `docs/TASKS.md`. Don't start backlog items without approval.

## 9. Open questions
- Q1: ~~Exact current URL of Ontario's OINP updates page.~~ Resolved 2026-12-07: ontario.ca has one updates page per year. See `docs/DATA_SOURCES.md`.
- Q2: Which other provinces' PNP pages to watch in v2?
- Q3: Custom domain, or the default `<user>.github.io/<repo>`?
