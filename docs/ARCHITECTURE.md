# Architecture

## Data flow
```
config/sources.yaml
        │  loaded + validated by tracker.config
        ▼
python -m tracker  ──►  tracker.pipeline.run()
                              │
            for each enabled source (own try/except boundary)
                              ▼
               tracker.sources.<type>.fetch(source, http)
                              │ uses tracker.http (UA, timeout, retries, rate limit)
                              ▼
               parse → models (pure functions, no I/O)
                              ▼
               tracker.tagging (news only)
                              ▼
               tracker.storage: load existing → merge/dedupe/retain
                              → validate against schemas/ → atomic write
                              ▼
                        site/data/*.json
                              ▼
  site/index.html + assets/app.js, site/oinp.html + assets/oinp-app.js (fetch + render)
```

## Modules (`src/tracker/`)
| Module | Responsibility | Does NOT |
|---|---|---|
| `__main__.py` | Parse CLI args, set up logging, call `pipeline.run`, map result to exit code | Contain business logic |
| `config.py` | Load `sources.yaml` into frozen dataclasses; validate fields; raise `ConfigError` | Fetch anything |
| `errors.py` | Exception hierarchy: `TrackerError` → `ConfigError`, `FetchError` (→ `NotFoundError`), `ParseError`, `ValidationError` | — |
| `http.py` | One shared `requests.Session`: User-Agent, timeout, retry/backoff, per-host rate limit; `NotFoundError` for HTTP 404 and 410 | Parse content |
| `models.py` | Frozen dataclasses `NewsItem`, `Draw`, `OinpDraw` (with `OinpCutoff`), `PageWatch`, `SourceStatus`, with `to_dict()` | Do I/O |
| `sources/__init__.py` | `FETCHERS`: the `fetch` function for each source type | — |
| `sources/base.py` | `Fetcher` protocol and `SourceResult` type | — |
| `sources/feed.py` | Atom/RSS → `NewsItem` via feedparser | Tag items |
| `sources/ee_draws.py` | IRCC EE JSON → `Draw`; strict field validation | Write files |
| `sources/page_watch.py` | HTML → extracted text → hash → `PageWatch` | Decide what changed (storage merge does) |
| `sources/oinp_draws.py` | Ontario's yearly OINP updates pages, and the saved history of earlier years, → `OinpDraw`; strict reading of each announcement and each saved draw | Write files |
| `tagging.py` | Whole-word, case-insensitive keyword tagging | Fetch anything |
| `text.py` | Plain-text helpers shared by sources: whitespace cleanup, word-boundary truncation | Know about any source |
| `storage.py` | Read existing JSON, merge, dedupe, retention, schema validation, atomic deterministic write | Fetch anything |
| `pipeline.py` | Orchestrate sources, isolate failures, build `meta.json` | Parse source formats |

## Design principles
- **Pure core, I/O at the edges:** Parsers take strings or bytes and return models, so tests feed fixtures directly.
- **Config over code:** New feeds and watched pages are YAML entries. A new source *type* needs a module.
- **Fail loudly, fail locally:** Raise specific exceptions inside a source and catch them only at the pipeline boundary.
- **Deterministic output:** Same input produces byte-identical JSON, so git history is a clean audit log.

## Testing strategy
- **Unit tests per module:**
  - parsers use real responses saved in `tests/fixtures/`,
  - merge, dedupe, and retention use small hand-written inputs.
- **Pipeline test:** One source raises, the others succeed. Assert valid output plus the correct `meta.json`.
- **Schema test:** Every fixture-driven output validates against `schemas/`.
- **Network guard:** `tests/conftest.py` has an autouse fixture that patches `requests.Session.request` and `HTTPAdapter.send` (which prepared requests use) to call `pytest.fail`. Any accidental `requests` call fails the test, even inside an `except Exception` block.
- **Test style:** Arrange / Act / Assert, one behaviour per test, names like `test_<unit>_<condition>_<expected>`.

## Frontend (`site/`)
- `index.html`: the Express Entry page, with the W1–W7 sections in SPEC §4.3
- `oinp.html`: the OINP page (W8–W9), with the same header (including "Copy link", W10), switch, banner and footer
- `assets/app.js`: entry module; lists the page's data files and the render function for each section, and connects the news filters
- `assets/loader.js`: loads a page's data files in parallel, with a timeout, and fills each part of the page as its own file arrives; one failing file or part leaves the others alone
- `assets/status.js`: "Last updated" and the out-of-date banner from `meta.json`, and the loading, empty and error states of every section
- `assets/render.js`: one render function per section, plus its empty and error messages; checks every record before showing it
- `assets/data.js`: checks for untrusted records shared by every page: lists, text, counts, safe link URLs (pure functions)
- `assets/oinp-app.js`: entry module of the OINP page; lists its data files and what each fills
- `assets/oinp-render.js`: the OINP draws table, 10 at a time, and the states of both OINP sections
- `assets/oinp-data.js`: stream names, which OINP draws are complete, and the lines of a draw's cut-off column (pure functions)
- `assets/oinp-insights.js`: the figures for the OINP insights: draw types, this year against last, a stream's draws and draw days (lowest score and invitations), invitations per year, the last 12 months (pure functions)
- `assets/oinp-dashboard.js`: fills the OINP insights section, using oinp-insights.js, periods.js and charts.js
- `assets/filters.js`: filter state ↔ URL query string, and matching news items against filters. Pure functions, except three small helpers that read and write the form
- `assets/format.js`: date and number formatting via `Intl`
- `assets/watches.js`: the order of the watched pages list, and which changes count as recent (pure functions)
- `assets/health.js`: which sources in `meta.json` are out of date, and the banner's warning text (pure functions)
- `assets/paging.js`: page sizes for the draws and news lists, the next count after "View more", and the count's text (pure functions)
- `assets/insights.js`: the figures for the Express Entry insights, worked out from the draws: program groups, yearly totals, this year against last, cut-off series (pure functions)
- `assets/periods.js`: the periods both insights sections compare: this year so far against the same dates last year, the last 12 months, days since the last draw, and the average gap between draw days (pure functions)
- `assets/scales.js`: chart scales, round axis ticks, and date ticks that fit the width (pure functions)
- `assets/charts.js`: the SVG column, line and paired charts, with their tooltips, keyboard support and resizing
- `assets/insight-parts.js`: the pieces both insights sections are built from: headline figures, legend entries, bar rows and the tables that are each chart's twin
- `assets/dashboard.js`: fills the Express Entry insights section, using insights.js, periods.js and charts.js
- `assets/share.js`: the header's "Copy link" button on both pages: which address to copy, copying it, and the status line (W10)
- `assets/dom.js`: helpers that create elements (including links from the data and `<time>` elements) and look them up, shared by the modules above
- `assets/styles.css`: mobile-first, CSS custom properties for colours and spacing

## Workflows
- `ci.yml`: push/PR → ruff, mypy, pytest
- `update.yml`: schedule + manual → pipeline → commit data if changed → deploy Pages

## Decisions
Record new decisions here: date, decision, why, alternatives considered.

- **D1 (2026-10-19) Static site + JSON committed to the repo.**
  - Why: free hosting; the committed JSON persists state between runs, which `first_seen_at` and change detection need; git history doubles as an audit log.
  - Rejected: a database or hosted backend (cost, complexity).
- **D2 (2026-10-19) Vanilla JS, no build step.**
  - Why: few moving parts, easy to maintain.
  - Rejected: React or Astro (overkill for one page).
- **D3 (2026-10-19) Change detection for pages without feeds.**
  - Why: no structured parsing that breaks whenever page layout changes.
  - Trade-off: we know *that* a page changed, not *what* changed. A diff view may come in v2.
- **D4 (2026-10-19) Config-driven source registry.**
  - Why: adding a source becomes a reviewable YAML change instead of new code.
- **D5 (2026-12-03) setuptools build, with coding standards enforced by ruff.**
  - Why: setuptools is the standard build backend and supports the `src/` layout directly. Ruff checks docstrings, type hints, `print`, commented-out code, and magic numbers, so CI catches violations instead of reviewers.
  - Rejected: hatchling (no benefit for one small package); ruff's default rules only (they miss most of the standards in CLAUDE.md).
- **D6 (2026-12-03) Strict config validation, with one exception for disabled sources.**
  - Why: unknown keys, misplaced selectors, and wrong types are nearly always typos, so the loader rejects them instead of ignoring them. Only enabled sources need a valid `http(s)` URL, so a source can be registered with a placeholder until its URL is confirmed.
  - Trade-off: types and jurisdictions are fixed lists in `config.py`, so the first source for a new province needs a small code and schema change. Later sources for that province are config only.
  - Rejected: requiring a valid URL for every source (it would reject the planned `oinp_updates` entry); ignoring unknown keys (a misspelled field would silently do nothing).
- **D7 (2026-12-03) Retries written in `HttpClient`, with rate limiting in the transport adapter.**
  - Why: the adapter sees every request, including retries and the redirects `requests` follows by itself, so nothing bypasses the limit. Retries wait 2 s, then 4 s.
  - Why fetch errors name only the exception type: library messages can vary between runs, and the text is committed in `meta.json`.
  - Rejected: urllib3's built-in `Retry` (it repeats requests below the adapter, so they would skip the rate limit).
- **D8 (2026-12-03) Strict schemas that check formats with patterns.**
  - Why: the `jsonschema` library ignores `format` unless it is set up specially, so timestamps, dates, hashes, and URLs use `pattern`. URLs must be `http(s)`, which keeps unsafe links such as `javascript:` out of the site's data. Unknown fields are rejected.
  - Trade-off: one bad record makes its whole file invalid, which fails the run (SPEC P5). Source modules must therefore catch bad values first, so that only that source fails.
- **D9 (2026-12-03) Storage validates everything before writing anything, and unchanged files keep their `generated_at`.**
  - Why: a failed validation leaves every file as it was, so the site never mixes data from different runs. Keeping the old time means `news.json` and `draws.json` appear in a commit only when their content changed.
  - Trade-off: `meta.json` and `watches.json` record when sources were last checked, so every run still produces a commit.
  - A corrupt stored file stops the run. Treating it as missing would overwrite the history with an empty start.
  - Rejected: a new `generated_at` in every file on every run (every file would show a change on every run).
- **D10 (2026-12-07) Feed parsing details.**
  - The stored `url` is the feed's own link. The canonical form is used only to compute the `id`.
  - Markup is stripped from a title or summary only when the feed marks it as HTML, so a plain-text title can't lose words that look like tags.
  - Content is passed to feedparser as a stream. Given a string or bytes, feedparser may try to open it as a URL or file.
  - The shared `Source` protocol in `sources/base.py` waits until TASKS 3.1, when all three source types exist to design it against.
- **D11 (2026-12-07) One `fetch` signature for every source type, and how a run is counted.**
  - Every source module's `fetch(source, http, now)` returns a `SourceResult`, so the pipeline treats all types alike. A new type needs a module and one `FETCHERS` entry.
  - Each source runs inside `except Exception`, the only broad catch in `src/`, so a bug in one source can't stop the others (SPEC P4). `pytest.fail` from the test network guard is not an `Exception`, so it still fails tests.
  - News counts as new only if it survives retention. Otherwise feed entries older than 365 days would count as new on every run.
  - A watched page is dropped when its source leaves the config, so a stale "changed" entry can't stay on the site.
- **D12 (2026-12-07) Page structure, security policy, and narrow-screen layout.**
  - A Content-Security-Policy `<meta>` tag allows only the site's own scripts, styles, and data. GitHub Pages can't set response headers, and feed text is untrusted, so this backs up the `textContent` rule. As a result the page has no inline scripts or `style` attributes, and `form-action 'none'` means the news filter form must never submit, so `app.js` has to cancel its submit event (TASKS 4.3).
  - The footer's data sources list is static HTML that links to human-facing pages, such as the IRCC newsroom instead of its API feed. Trade-off: adding a source also means adding a footer link (listed in DATA_SOURCES.md, "Links on the website"). Rejected: building the list from `meta.json`, which has no source names or URLs, so it would need a schema change.
  - The yearly OINP updates page is left out of the footer because its URL changes every year. The OINP main page links to it.
  - On narrow screens the draws table keeps a 36rem minimum width and scrolls sideways inside a focusable region. WCAG 1.4.10 allows this for data tables. The cut-off column and an edge shadow show that it scrolls. Rejected: restyling rows as stacked cards, because changing a table's `display` removes its table semantics in some screen readers. (Replaced by D23: phones now get stacked rows, with explicit roles. The scrolling stays as a fallback.)
  - Colours are defined only as `:root` custom properties, and `tests/test_site.py` checks each foreground and background pair against WCAG 2.1 AA.
- **D13 (2026-12-07) How the page loads and shows data.**
  - All four files are requested at once, and each section renders as soon as its own file arrives. A failed, slow, or malformed file puts only its own section in the error state. Requests give up after 15 s, so no section says "Loading…" forever.
  - Requests use `cache: "no-cache"`. GitHub Pages lets browsers keep files for 10 minutes, and this makes the browser check for a newer version on every visit. An unchanged file costs only a 304 reply.
  - The data is untrusted even though the pipeline validates it. A record with missing or wrongly typed fields is skipped (and counted in the console). A file without its top-level list shows the error state. A URL becomes a link only if it starts with `http://` or `https://`, and otherwise shows as plain text.
  - Dates use the `en-CA` locale. Timestamps show in the visitor's time zone with the zone name. Draw dates have no time, so they are formatted in UTC, which keeps the same calendar day in every time zone.
  - News items also show the source's summary, which SPEC W4 doesn't list, because the search filter matches summaries and a match should be visible. Changed pages don't show their snippet, because it is the page's opening text, not what changed. (Superseded by D16.)
  - `render.js` holds the section renderers, so `app.js` only loads files and wires the filters, and can re-render the news list from the items it already has.
  - Testing: the project has no JavaScript test runner. `tests/test_scripts.py` checks the modules as text (no HTML sinks, JSDoc, relative imports, ids and classes that exist). Behaviour was checked by loading the page in a browser with normal, broken, and hostile data. Rejected for now: Node's built-in test runner, which would add Node to the toolchain and CI. (Superseded by D14.)
- **D14 (2026-12-08) JavaScript unit tests with Node's built-in test runner, and how the filters behave.**
  - The filter logic (URL ↔ state, matching) is the part of the page most likely to break unnoticed, so it gets real unit tests in `tests/js/`. They use only `node:test` and `node:assert`: no npm packages, no `package.json`, and nothing added to the site.
  - `tests/test_js.py` runs them, so `pytest` stays the single test command. Without Node 22 or later the test is skipped locally. In CI, where `CI` is set and `actions/setup-node` installs Node 24, a missing Node fails instead. The run uses `TZ=America/Vancouver`, west of UTC, where a date handled in the wrong time zone shows the day before.
  - Node 22 is the minimum because it loads `site/assets/*.js` as ES modules without a `package.json` that says so.
  - Modules the tests import (`filters.js`, `format.js`) must not touch the page when imported. Anything that needs the DOM takes the element as a parameter.
  - Tags match if an item has any selected tag, the usual behaviour for a list of checkboxes. Search needs every word, ignoring case and accents, so adding words narrows the list. All filters apply together.
  - The URL is updated with `history.replaceState`, so typing a search doesn't add a Back-button step for every key. Values the page doesn't offer are dropped from the URL when the page loads.
  - The tag checkboxes come from the tags in `news.json`, sorted alphabetically, so a tag with no items never appears.
  - Rejected: a browser-based test page (it needs a person to open it, or a browser in CI that can report results), and JavaScript test frameworks from npm (a dependency tree for a few pure functions).
- **D15 (2026-12-08) How the page decides the data is out of date.**
  - `meta.json` has no "enabled" field, and a disabled source is recorded as `skipped`. So the banner checks only sources that ran (`ok` or `error`). A source left out of a `--source` run is also `skipped` and is ignored for that run, which is acceptable because the scheduled run always runs every source.
  - A checked source with `last_success_at: null` has never worked, so it counts as out of date.
  - Age is measured from the visitor's clock, not from `generated_at`. When the scheduled workflow stops (GitHub disables schedules in repositories without activity for 60 days), every source ages and the banner says the whole page is out of date.
  - The warning gives a count ("2 of 6 sources") instead of names, because `meta.json` holds source ids, which mean little to visitors. Adding names would change the schema.
  - The check is a pure function in `health.js`, tested in `tests/js/health.test.mjs`, including the exact 48-hour boundary.
- **D16 (2026-12-08) List every watched page, with its opening text.**
  - Requested so the OINP pages are visible. Before, a watched page appeared only in the 14 days after a change, so the section was empty most of the time, and always on a new site.
  - Each page shows its `snippet` in a `<blockquote>`, so it reads as text quoted from the page, not as a description of what changed. The pipeline already stores it (SPEC §5.3), so this needed no pipeline or schema change.
  - Recent changes are marked with the words "Changed recently" and sorted first. The order and the 14-day rule are pure functions in `watches.js`, tested in `tests/js/watches.test.mjs`.
  - The section keeps its `changes` element ids, so only its heading and contents changed.
  - Not done: an Ontario news feed and OINP invitation rounds. They are larger changes and would need new or newly verified sources.
- **D17 (2026-12-08) Daily updates, and how the update workflow commits and deploys.**
  - The pipeline runs once a day instead of every 4 hours (owner's decision). It runs at 10:23 UTC, early morning in Canada, so the previous day's news and draws are on the site by the morning. The minute is away from the top of the hour, when GitHub delays scheduled runs most.
  - The 48-hour stale limit (SPEC W1) stays. With daily runs it means two missed updates in a row, so one failed or late run never shows the banner.
  - One workflow both commits and deploys. A push made with `GITHUB_TOKEN` doesn't start other workflows, so a separate deploy workflow would never run after a data commit.
  - The `update` job packages `site/` after its commit, and the `deploy` job only deploys that package. Only `update` can write to the repo, and only `deploy` can publish to Pages.
  - Before pushing, the data commit is rebased onto anything pushed while the pipeline ran. It touches only `site/data/`, so this can't conflict with code changes.
  - Code changes reach the live site on the next daily run, or straight away when the workflow is started by hand. Deploying on every push was not added, because each run would also fetch every source.
  - GitHub Pages is set to build from GitHub Actions (the repo's Settings → Pages), not from a branch.
  - `tests/test_workflows.py` checks both workflows against `.claude/rules/github-actions.md`.
- **D18 (2026-12-08) An app-store look, distinct from government sites.**
  - Owner's request: the site should look nothing like the official IRCC pages, and instead like a phone app store. It uses a light grey background, white rounded cards, large bold titles, small uppercase labels above titles, pill-shaped controls, and one blue accent. The header shows the site like an app's product page, with an icon tile and the word "Unofficial".
  - Controls stay real form elements: the jurisdiction radios look like a segmented control and the tag checkboxes like chips. Each input is transparent and covers its whole label, so it stays focusable and clickable, and screen readers announce it as before. Their look depends on CSS `:has()`, supported by all current browsers. A ticked chip also shows a tick, so the state never relies on colour alone.
  - In news and watched-page cards the title link stretches over the whole card, so the card is one tap target, and the focus ring goes around the card. In the markup the source and date follow the title, so screen readers reach the title first. CSS shows them above it.
  - Each watched page has an icon tile ("CA", "ON"). Its colour comes from a `data-jurisdiction` attribute, not a class, because the value comes from the data. It is hidden from screen readers, because the status line names the jurisdiction.
  - The draws table stays a real table inside a card. Each CRS cut-off sits in a pill, and the "See all" link next to the heading has hidden text naming where it goes.
  - Not done: a dark mode. It would need a second palette and its own contrast checks.
- **D19 (2026-12-15) Express Entry insights, drawn as SVG without a chart library.**
  - Owner's request: a dashboard that makes the site more insightful, from data it already has. It uses only `draws.json`: 460 rounds since 2015 make a strong history. The news feeds return only their latest 50 to 100 items, so news per month or per tag would show gaps that aren't real.
  - The figures are worked out in the browser, so the pipeline, the data files and the schemas are unchanged.
  - The charts are built with the DOM as SVG, which keeps the "no third-party JavaScript" rule and the CSP. Text is set with `textContent`. Colours come from classes such as `group-cec`, and tooltips and bar widths are set through CSSOM properties, which the CSP allows (it blocks only style attributes). A test bans `setAttribute("style")`.
  - IRCC's program names are free text and change between versions. `classify()` in `insights.js` maps them by keyword to a display name and one of five groups, and anything unknown becomes an "Other targeted round", so a new category never breaks the page. The tests cover every name in the data on 2026-12-15.
  - The five group colours are the first five slots of a validated chart palette, in its order (blue, orange, aqua, yellow, magenta). That order passed a colour-blindness check of neighbouring colours; swapping magenta and yellow failed it. Yellow goes to "Other targeted rounds", which never gets a trend line of its own, because its rounds mix occupations with very different cut-offs. Four of the colours are below 3:1 on white, so every chart also has a text summary, labels, and a table view. A test ties each group to its colour slot.
  - Charts follow common chart-design rules: one value axis, thin marks, a 2px gap between stacked parts, rounded tops on columns, hairline gridlines, and few labels (only the latest value). The tooltip shows every group for a year and is never the only way to read a value. A chart can be focused, and the arrow keys, Home and End move between years or rounds.
  - The trend's program and period controls sit above its chart, outside the card, as a segmented control like the news filters. They are not kept in the URL: the news filters own the query string and rewrite it, and the trend's choices change only a view.
  - `draws.json` fills two sections, so `app.js` now loads each file once and renders each section from it separately. If one fails, the other still shows.
  - Not done: other provinces' draws, and charts of the news.
- **D20 (2026-12-15) A red and white "CA" icon, as the favicon and in the header.**
  - Owner's choice: white "CA" on a red rounded square. The header's icon tile changed from blue-purple to the same red, so the tab icon and the page match. The site's accent colour stays blue.
  - The red is a bright gradient (`#dc2f3a` to `#a50f2b`), unlike canada.ca's muted brick red, and there is no flag or maple leaf, so the site still doesn't look official. White "CA" on both ends of the gradient passes 4.5:1, which `tests/test_site.py` checks.
  - `assets/favicon.svg` draws the letters as strokes, not text, so the icon looks the same without any font. A test checks that its gradient uses the header icon's colour tokens, and that it is well-formed XML (browsers skip an icon that isn't).
  - Two PNG copies cover the rest: `favicon-32.png` (transparent corners) for browsers without SVG icons, and `apple-touch-icon.png` (180 px, square to the edges, because iOS rounds home-screen icons itself and fills transparent corners with black). They were drawn from the SVG's shapes by a one-off script using only Python's standard library, and checked by eye against the SVG. If the SVG changes, redraw them to match.
- **D21 (2026-12-15) The site is called Canada Immigration Dashboard.**
  - Owner's decision, replacing "Canada Immigration Tracker", now that the site has charts. The new name is in the page title and headline, the docs, the update workflow's name ("Update immigration dashboard"), and the User-Agent the pipeline sends (`CanadaImmigrationDashboard/1.0`, with the same contact URL).
  - The Python package keeps its name, `tracker` (`python -m tracker`). It is an internal name that visitors never see, and renaming it would touch every module, test and command for no visible change.
  - Renaming the workflow doesn't affect its runs or schedule: GitHub tracks a workflow by its file, `update.yml`.
- **D22 (2026-12-15) The draws and news lists start at 10 items, with "View more".**
  - Owner's request. Draws: each press adds 10 rounds, because there are hundreds. News: one press shows every remaining match, because there are only dozens. Both page sizes live in `paging.js`.
  - It is a "View more" button, not page numbers or infinite scrolling: the footer stays reachable, and keyboard and screen reader users decide when more loads.
  - Focus: while the draws button still shows, focus stays on it, so pressing it again adds another 10. When it disappears, focus moves to the table, which takes focus already as a scrollable region, instead of dropping to the top of the page. After news "View more", focus moves to the first newly shown item's link.
  - The news count is "items shown of items matching", not "matching of all", so it also tells how many "View more" would add. Any filter change starts again from 10, so a new filter never opens a long list by surprise. How many show is not kept in the URL, which holds only the filters.
  - The draws caption no longer names a number, because the number changes; the count below the table says it.
- **D23 (2026-12-16) Phone layout for the draws, and a page that doesn't jump while it loads.**
  - Owner's request: on phones the CRS cut-off must show without scrolling sideways. Below the 48rem breakpoint each draw becomes a small card row: round and date in small capitals, the category, the invitations, and the cut-off pill on the right. The column headings stay for screen readers only, and short labels ("Round", "invitations", "CRS") that screen readers skip stand in for them on screen. This replaces D12's sideways scrolling, which stays only as a fallback.
  - D12 rejected this layout because some browsers stop reporting a restyled table to screen readers. The table now states its roles (`table`, `rowgroup`, `row`, `columnheader`, `rowheader`, `cell`) and its name, which keeps it a table either way. Rejected: shrinking the columns, which left the category about 70 px wide at 360 px.
  - PageSpeed measured a layout shift of 0.45 (mobile) and 0.79 (desktop), which was the whole drop in its Performance score. The cause: the draws section grew from one "Loading draws…" line to the full table and pushed the sections below it, already on screen, out of view. While the draws load, their message now sits in an empty card of about the table's height (`--draws-reserve`: 68rem on phones, 42.5rem from 48rem up, measured at 412 and 1350 px wide, PageSpeed's sizes). In headless Chromium with the data delayed by 1 s, the shift went from 0.41 to 0. If the rows change height (more columns, a different page size), measure the section again and update the two values. On phones "Last updated" always puts the time on its own line, so the header doesn't grow when the time arrives.
  - `index.html` preloads every module `app.js` imports (`<link rel="modulepreload">`), so they download together instead of one level of imports at a time, and the data requests start sooner. `tests/test_site.py` checks the list against the imports.
  - The footer's data source links are padded to 26 px tall, because stacked 18 px links failed PageSpeed's touch-target check (WCAG 2.5.8, 24 px), which was the only accessibility item it flagged.
  - Not done, from the same report: longer cache lifetimes (GitHub Pages caches every file for 10 minutes and allows no custom headers), minifying (about 9 KiB, and the site has no build step, D2; Pages already compresses files), and a stylesheet that doesn't block rendering (it would flash an unstyled page, and the CSP forbids inline styles). The data isn't preloaded either: `app.js` fetches it with `cache: "no-cache"`, which a preload wouldn't match, so the files would download twice.
- **D24 (2026-12-16) Release criteria leave out PageSpeed scores.**
  - Owner's decision at the 1.0.0 release: the Lighthouse accessibility score (90 or higher) is no longer a SPEC §7 criterion, and no PageSpeed or Lighthouse score is a requirement. Scores change with Lighthouse versions and test conditions, and the project can't run Lighthouse in CI without adding npm packages.
  - Accessibility is still required by SPEC §6 and checked by `tests/test_site.py`: colour contrast, labels, headings, landmarks, keyboard access to the charts and tables, and the footer links' size. A PageSpeed report is still a useful manual check, as in D23.
- **D25 (2026-12-17) OINP draws come from Ontario's yearly updates pages, from 2025 on.**
  - Owner's request: an OINP page like the Express Entry one. Ontario publishes no data file of its draws. Each draw is a few sentences on a yearly "program updates" page, so `sources/oinp_draws.py` reads them with patterns. Like the Express Entry source (F2), it fails as a whole on a draw it can't read, so new wording shows up in `meta.json` instead of as wrong numbers.
  - From 2025 on, by the owner's choice: the 2020 and 2022–2024 pages answer automated requests with a bot check every time, and the project doesn't work around bot protection. The older pages also use other wording. The draws of 2021 to 2024 were added later from a saved copy (D28).
  - Not merged (SPEC §5.5): a successful run replaces every OINP draw. The pages hold the whole history, and IDs come from titles, so a merge would keep a stale copy of any draw whose title Ontario edits. The cost: one unreadable year fails the source, and the stored draws stay as they were until every page reads again.
  - A missing page for the current year means no draws yet, so January doesn't show an error. `http.py` raises `NotFoundError`, a kind of `FetchError`, for HTTP 404 and 410, so every other source still treats a missing page as a failure.
  - The `oinp_updates` page watch reads the same page as the current year's OINP draws, so the page is downloaded twice per run, a second apart. Sharing one download would tie two source types together to save one request.
  - Rejected: fuzzy matching or a language model to read the wording (not deterministic, and new dependencies); storing only the totals (the cut-off of each stream is what visitors look for).
- **D26 (2026-12-17) The OINP draws get a page of their own, with a switch between the two pages.**
  - Owner's choice: a separate page, `oinp.html`, rather than more sections on the home page, so each page stays about one program. A switch of two links under the header leads between them. Links, not buttons, because each choice is a page with its own address; the current one has `aria-current="page"`. The news and watched pages stay on the home page.
  - The site has no build step (D2), so the header and footer are written out in both pages. `tests/test_site.py` checks that the footers match, and runs the checks that apply to any page on both. The shared code moved into `data.js`, `status.js` and `loader.js`, so the OINP page doesn't load the Express Entry modules.
  - One row per draw, with its title as the row header: a draw has no number of its own, and its title says who was invited. The last column lists every stream of the draw with its lowest score. A stream whose score the announcement leaves out still shows, as "Not published", so a missing score isn't mistaken for a missing stream.
  - The loading card holds 120rem on phones and 72rem from 48rem up, measured as in D23 at 412 and 1350 px wide with the draws of 2025 and 2026. Ten OINP draws are taller than the screen at both sizes, so any later difference moves only content that is off screen.
- **D27 (2026-12-17) OINP insights count invitations by draw type, and chart each stream's lowest score per draw day.**
  - Owner's request, with W7 as the model. Invitations per month rather than per year, because 2025 and 2026 alone would make two columns, one of them a part year. Replaced by invitations per year once the draws went back to 2021 (D28).
  - Ontario gives one number of invitations per draw, even for a draw that covers three streams, so a per-stream count would have to guess. Invitations are counted by draw type instead: the family of the draw's first stream. Every draw of 2025 and 2026 keeps to one family. An unknown stream counts as "Other streams", so a new stream never breaks the page. A draw with no number (two in June 2025) counts as a draw and adds nothing, and each total says how many draws it leaves out rather than guessing.
  - Score cut-offs are per stream, so the trend is per stream. Ontario often holds several draws on one day for different jobs or regions, with cut-offs as far apart as 53 and 61. One line through every cut-off would zigzag on each such day, so each draw day is one point, its lowest cut-off: the lowest score that got an invitation in the stream that day. The tooltip gives the day's highest and number of draws, and the table lists every cut-off. A line needs two points, so a stream with one draw day so far gets a sentence instead. D29 put the stream's invitations under the line.
  - The draw types take the first three series colours, in order, as the program groups do (D19), and "Other streams" the fourth. A stream's line takes its type's colour.
  - Shared with the Express Entry insights: `periods.js` (this year against last, the last 12 months, gaps between draw days) and `insight-parts.js` (tiles, legends, bars, tables), so the OINP page doesn't load the Express Entry modules. Two changes there apply to both pages: in a chart's table view, a column whose cells are all short (dates, groups such as "TEER 0–3") stays on one line, so a column of long draw titles can't squeeze it; and a count such as "3 draws" never breaks between the number and the noun.
  - Rejected: draw types from keywords in the titles (healthcare, regional, francophone and so on). The titles are free text, and the type of most draws would rest on guesses.
- **D28 (2026-12-22) The OINP draws of 2021 to 2024 come from a saved copy, one row per stream.**
  - Owner's request: insights for the years before 2025, whose updates pages refuse automated requests (D25). The owner copied the tables of Ontario's "Invitations to apply to the OINP" page by hand. They became `config/oinp_history.json`, which the `oinp_draws` source reads before downloading the yearly pages, through the source's `history` key. Provenance, conversion rules and known differences are in `docs/DATA_SOURCES.md`.
  - Kept in `config/`, not `tests/fixtures/` or `site/data/`: it is input the pipeline reads, like `sources.yaml`, and `site/data/` stays generated. It is read as strictly as a page: the exact fields, the limits of SPEC §5.5, and a date before `first_year`, so 2025 can't come from both places. A broken file fails the source before any download, and the stored draws stay as they were (P4). A test checks the file's totals per year, so an accidental edit shows up.
  - One draw per table row, which is one stream's part of a draw, because that's how the copy lists them. Rebuilding Ontario's announcements by grouping rows of the same day would be a guess: several draws often share a day. So before 2025 a draw has one stream, and the draws intro says so. The "Showing N of M draws" count and the draws per year count rows, not announcements.
  - Rows are kept as copied, even where five of them disagree with the yearly totals printed on the same page (DATA_SOURCES). Each gap matches one or two rows, so the rows look right and the totals look stale; leaving rows out would lose real draws, and changing numbers would invent data. The one row that is clearly misplaced, a 2024 draw in a 2023 table that repeats another row, is dropped.
  - Invitations per year instead of per month: six years of months would be about 70 thin columns, and the yearly columns now compare whole years. The current year's column says "so far".
  - The 12 Entrepreneur draws (2021 to 2023) are their own stream and draw type, rather than "Other streams". The Entrepreneur draw type takes the fourth series colour and "Other streams" moves to the fifth; D19 validated the first five in order. The page's stream picker has a seventh choice. D19 kept yellow off trend lines, but here it is the only line on the chart, so no neighbouring colour has to be told apart from it, and, as with every colour below 3:1 on white, the summary, the point labels and the table carry the values.
  - Rejected: fetching the old pages through a browser or a third-party copy (it would work around bot protection, or rest on someone else's transcription); keeping the copy in the repository (the owner's choice; only the converted draws are needed).
- **D29 (2026-12-22) A stream's OINP chart pairs its lowest scores with its invitations, one slot per draw day.**
  - Owner's request: the score chart didn't show invitations, and another kind of chart was welcome. The owner chose two panels on one axis, scores above invitations, from three options. Two panels rather than a second y-axis on one plot: on one plot, the two scales' alignment is arbitrary, yet it makes any match between the measures look meaningful. Rejected: a bubble chart sized by invitations (areas are hard to compare or read exactly), and invitations only in the tooltip and table (nothing to see).
  - One slot per draw day rather than a time axis. At 360 px, Foreign Worker's 58 draw days over five years get about 0.15 px a day, and 43 of the 57 gaps between them are narrower than a column, so columns would hide each other. Equal slots keep every day visible and lined up with its point. The cost, that width shows draw days rather than time, is marked by year dividers and labels and stated in the intro. The Express Entry line keeps its time axis.
  - Per-stream invitations are exact before 2025, when each row is one stream's part of a draw, and for draws for one stream. Since 2025, 37 draws covered two or three streams with one number. A stream's column includes those whole numbers, because they hold its invitations, but in grey above its own colour, and the legend, tooltip, summary and table call them shared. Splitting them by a guess was rejected, as in D27.
  - The grey (`--color-chart-shared`, #c7c7cc) passed the palette validator's colour-blindness and normal-vision checks against each of the five series colours; the mid greys tried failed against aqua or pink. It is light, 1.7:1 on white, so, as for the other colours below 3:1, the tooltip, summary and table carry its values. Hatching was rejected: texture should be an opt-in, not a default.
  - The table lists every draw that included the stream, with its invitations and other streams, instead of every cut-off, so it holds every value the chart shows, including draws without a score. A draw with several cut-offs for the stream, such as TEER ranges, lists them in one cell.
  - `charts.js` gains `drawPairedChart`, which reuses the column, axis, tooltip and keyboard code. Dots mark each day only while they fit apart; the latest value and the latest column's total are labelled beside their marks.
- **D30 (2026-12-22) A "Copy link" button in the header copies the page's address.**
  - Owner's request, to share the pages. The owner chose the header's top-right corner over a floating button, which would cover table rows, charts or footer links on a phone, and copying over the phone's share sheet (the Web Share API), so the button does the same everywhere.
  - It copies `location.href` without its fragment, so filtered news views (W4) can be shared as they are. It uses the Clipboard API (`navigator.clipboard.writeText`), which needs a secure page and a press, both true on GitHub Pages. When the browser refuses, the status line says to use the address bar. Rejected: the old `document.execCommand("copy")` with a hidden text field, which browsers have deprecated.
  - At 360 px, the header's text column is 248 px wide and the word "Immigration" needs 207 px of it, so the button can't take a column of its own. It floats at the top of the text column: only the lines beside it get shorter, and on phones it is a 44 px round icon button. From 48rem up it shows its name as well.
  - The status line is a live region that stays in place while empty, because some screen readers miss a region that appears with its message. It hangs under the button, absolutely positioned, so a message never moves the page (D23).
  - The button starts with `visibility: hidden`, which keeps its room but removes it from view, the tab order and the accessibility tree until `share.js` runs.
