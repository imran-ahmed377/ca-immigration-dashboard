# Tasks

How to use this file:
- Work top to bottom and do only one task per session unless told otherwise.
- Each task lists the SPEC sections it implements and a "Done when" check.
- Tick `[x]` only after every "Done when" item is true and lint, types, and tests pass.

## Milestone 0: Project setup
- [x] **0.1 Scaffold the repo.** Refs: CLAUDE.md, ARCHITECTURE.md
  - Create `pyproject.toml`:
    - package `tracker` in `src/`, Python >= 3.12,
    - runtime deps from CLAUDE.md, plus `dev` extras (pytest, pytest-cov, ruff, mypy, types-requests, types-PyYAML),
    - ruff, mypy (strict for `src/`), and pytest config.
  - Create `.gitignore` (Python, venv, `.env`, `CLAUDE.local.md`), empty package modules with header docstrings, `tests/` folder, and `site/data/.gitkeep`.
  - Done when: `pip install -e ".[dev]"` works, and ruff, mypy, and pytest (one smoke test) all pass.
- [x] **0.2 Network guard for tests.** Refs: ARCHITECTURE "Testing strategy"
  - Done when: an autouse fixture in `tests/conftest.py` makes any `requests` call raise, and a test proves it.
- [x] **0.3 CI workflow.** Refs: SPEC A2
  - Done when: `.github/workflows/ci.yml` runs ruff, mypy, and pytest on push and pull requests, and passes on GitHub.

## Milestone 1: Core infrastructure
- [x] **1.1 Errors + config loader.** Refs: SPEC §4.1, DATA_SOURCES.md
  - `errors.py`, plus `config.py` with frozen dataclasses and validation (unique IDs, known types, `selector` only for page_watch, etc.).
  - Add `config/sources.yaml` exactly as shown in DATA_SOURCES.md.
  - Done when: tests cover a valid config and at least 4 invalid-config cases.
- [x] **1.2 HTTP client.** Refs: SPEC P7
  - Done when: tests with a mocked transport cover the User-Agent header, timeout, retry on 5xx, no retry on 4xx, and rate limiting.
- [x] **1.3 Models + JSON Schemas.** Refs: SPEC §5
  - Done when: `models.py` dataclasses and `schemas/*.schema.json` exist, and a test checks that `to_dict()` output validates against each schema.
- [x] **1.4 Storage.** Refs: SPEC P2, P3, P5, P6
  - Done when: tests cover load-missing-file, merge, dedupe, retention, invalid output rejected, and byte-identical output for identical input.

## Milestone 2: Sources
- [x] **2.1 Capture fixtures and verify sources.** Refs: DATA_SOURCES.md. ASK BEFORE STARTING: this task uses the network.
  - Download one real response per v1 source into `tests/fixtures/`.
  - Confirm the `ee_draws` field names and update DATA_SOURCES.md.
  - Find and confirm the OINP updates URL, set it in config, and set `enabled: true`.
  - Add rows to the verification log.
  - Done when: the fixtures are committed and DATA_SOURCES.md has no remaining "UNVERIFIED" or "TODO" entries for v1.
- [x] **2.2 Feed source.** Refs: SPEC F1, §5.1. Done when: fixture tests cover parsing, canonical URL/id, summary cleanup and truncation, and missing dates.
- [x] **2.3 Express Entry source.** Refs: SPEC F2, §5.2. Done when: fixture tests pass, and malformed payloads (missing `rounds`, missing field, bad number) raise `ParseError`.
- [x] **2.4 Page watch source.** Refs: SPEC F3, §5.3. Done when: tests cover baseline, unchanged, changed, `ignore_selectors`, and missing selector (raises `ParseError`).
- [x] **2.5 Tagging.** Refs: SPEC F4. Done when: tests cover whole-word matching (e.g. "CRS" must not match "CRSX") and case-insensitivity.

## Milestone 3: Pipeline
- [x] **3.1 Orchestration.** Refs: SPEC P4, §5.4. Done when: a test where one source raises still produces valid files and the correct `meta.json`, including `last_success_at` carried forward.
- [x] **3.2 CLI.** Refs: SPEC P1, P8. Done when: tests cover `--source`, `--dry-run` (no files written), and all three exit codes.
- [x] **3.3 First real run.** ASK BEFORE STARTING. Run `python -m tracker`, show me a summary of each output file, and fix any issues found.

## Milestone 4: Website
- [x] **4.1 Page structure + styles.** Refs: SPEC W1–W6, §6. Semantic HTML, mobile-first CSS, disclaimer footer.
- [x] **4.2 Rendering.** Refs: SPEC W1–W4, W6. Load the JSON files in parallel and render each section, with loading, empty, and error states. Use `textContent` only.
- [x] **4.3 Filters.** Refs: SPEC W4. Jurisdiction, tag, and search, with state synced to the URL query string.
- [x] **4.4 Health banner.** Refs: SPEC W1. Done when: manually editing a local copy of `meta.json` to a stale date shows the banner.
- [x] **4.5 Show every watched page.** Refs: SPEC W3. Added 2026-12-08 so the OINP pages are visible before they change.
- [x] **4.6 Express Entry insights.** Refs: SPEC W7. Added 2026-12-15 at the owner's request. Done when: the figures, the trend chart with its controls, the yearly chart and the 12-month list render from `draws.json` at 1280 px and 360 px, each chart has a summary and a table view, and the figures are tested in `tests/js/`.
- [x] **4.7 Favicon.** Added 2026-12-15 at the owner's request: white "CA" on a red tile, which the header icon now matches. Done when: the page links an SVG icon, a 32 px PNG and a 180 px home-screen icon, all local and tested.
- [x] **4.8 "View more" for draws and news.** Refs: SPEC W2, W4. Added 2026-12-15 at the owner's request. Done when: each list starts at 10 items, "View more" adds 10 draws or shows the rest of the news, focus never drops to the top of the page, a filter change resets the news to 10, and the paging logic is tested in `tests/js/`.
- [x] **4.9 Phone draws layout, layout shift, and touch targets.** Refs: SPEC W2, §6. Added 2026-12-16 at the owner's request, from a PageSpeed report. Done when: at 360 px the draws show every column without scrolling sideways, the loading page doesn't shift when the data arrives (measured in headless Chromium), the footer links pass the 24 px target check, and tests cover the roles, the reserved space, the module preloads and the link size.

## Milestone 5: Automation and release
- [x] **5.1 Update workflow.** Refs: SPEC A1, `.claude/rules/github-actions.md`. Done when: a manual `workflow_dispatch` run on GitHub commits data (if changed) and deploys Pages successfully.
- [x] **5.2 README.** Done when: someone could set up the project from scratch by following it.
- [x] **5.3 Release v1.0.0.** Done when: SPEC §7 checklist is complete, CHANGELOG has a 1.0.0 section, and a git tag `v1.0.0` exists.

## Milestone 6: OINP draws
Added 2026-12-17 at the owner's request: a separate OINP page like the Express Entry one, built from Ontario's yearly program updates pages, 2025 onward. Research notes are in `docs/DATA_SOURCES.md`.
- [x] **6.1 OINP draws source.** Refs: SPEC F5, §5.5. Done when: a new `oinp_draws` source type reads every draw announced on the 2025 and 2026 updates pages (date, title, link, invitations, streams, score cut-offs); tests cover every wording on those pages using saved excerpts; a current-year page that doesn't exist yet counts as no draws; and the pipeline writes `site/data/oinp_draws.json`, which has a schema.
- [x] **6.2 OINP page.** Refs: SPEC W8. Done when: `oinp.html` lists the OINP draws in a table (10 at a time with "View more", and the phone layout), both pages have an "Express Entry | OINP" switch, and the page has loading, empty and error states.
- [x] **6.3 OINP insights.** Refs: SPEC W9. Done when: the figures, the cut-off over time per stream, invitations per month by draw type, and the last 12 months render at 1280 px and 360 px; each chart has a summary and a table view; and the figures are tested in `tests/js/`.
- [x] **6.4 OINP draws of 2021–2024.** Refs: SPEC F5, §5.5, W8, W9; ARCHITECTURE D28. Added 2026-12-22 at the owner's request. Done when: the owner's copy of Ontario's invitations tables is saved as `config/oinp_history.json` (one draw per row, 2021 to 2024), the `oinp_draws` source reads it strictly before the yearly pages, the Entrepreneur stream is recognized, the insights chart invitations per year from 2021, the differences from Ontario's yearly totals are recorded in `docs/DATA_SOURCES.md`, and the copy itself stays out of the repository.
- [x] **6.5 OINP scores with invitations.** Refs: SPEC W9; ARCHITECTURE D29. Added 2026-12-22 at the owner's request. Done when: the stream chart shows each draw day's lowest score above its invitations on one axis of draw days, with invitations of draws shared with other streams kept apart in grey; the tooltip, summary and table give every value; it renders at 1280 px and 360 px; and the figures are tested in `tests/js/`.

## Milestone 7: Sharing
Added 2026-12-22 at the owner's request.
- [x] **7.1 Copy link button.** Refs: SPEC W10; ARCHITECTURE D30. Done when: both pages have a "Copy link" button in the header's top-right corner that copies the page's address (filters included, without a fragment), says whether it worked in a live status line, fits at 360 px and 1280 px without moving the page, and its logic is tested in `tests/js/`.

## Backlog (v2): do not start without approval
- Atom feed of this site, so users can subscribe
- Alerts for new draws (email or Telegram via Actions secrets)
- Plain-language AI summaries of IRCC releases (Anthropic API key in secrets, clearly labelled as AI-generated, always linked to source)
- More provinces' PNP pages; Canada Gazette; IRCC processing times
- "What changed" diff view for watched pages
