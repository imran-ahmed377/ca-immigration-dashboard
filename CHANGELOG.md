# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/).

## [Unreleased]
### Added
- OINP draws source, which reads every draw on Ontario's yearly program updates pages from 2025 on (date, streams, invitations and score cut-offs) into `site/data/oinp_draws.json`.
- OINP page (`oinp.html`) with the most recent OINP draws, 10 at a time, and a switch between it and the Express Entry page.
- OINP insights: this year's invitations and draws against last year, each stream's lowest score above its invitations on each draw day (with draws shared with other streams in grey), invitations per year by draw type, and the last 12 months by draw type.
- OINP draws from May 2021 to 2024, from a saved copy of Ontario's invitations tables (`config/oinp_history.json`), because the yearly pages for those years refuse automated requests. Before 2025 each stream's part of a draw is its own row. The Entrepreneur stream is recognized, and its draws are a draw type of their own.
- A "Copy link" button in the corner of both pages' header, which copies the page's address, with any news filters, to share it.

### Changed
- In the insights' table views, short columns such as dates stay on one line, and a count such as "3 rounds" no longer breaks between the number and the word.

## [1.0.0] - 2026-12-16
### Added
- Project documentation: CLAUDE.md, SPEC, ARCHITECTURE, DATA_SOURCES, TASKS, coding rules.
- Python package scaffold (`src/tracker/`) with ruff, mypy, and pytest configuration and a smoke test.
- Test guard that fails any test that tries to use the network through `requests`.
- MIT license file.
- CI workflow that runs ruff, mypy, and pytest on every push and pull request.
- Source registry (`config/sources.yaml`) with a validating loader, and the shared exception hierarchy.
- HTTP client with a 20-second timeout, retries for timeouts and server errors, and a limit of one request per second per host.
- Data models and JSON Schemas for the four files in `site/data/`.
- Express Entry round numbers are stored as text, because two early rounds are numbered `91a` and `91b`.
- Storage that merges new data into the existing files, applies retention limits, and writes only validated output.
- Real responses from each source saved as test fixtures. Source details verified, and the OINP updates page enabled.
- Watch on the main OINP page, which links to the current year's updates page.
- Feed source that turns Atom and RSS entries into news items, with canonical IDs and cleaned, shortened summaries.
- Express Entry source that reads IRCC's rounds file strictly, so a format change fails loudly instead of storing wrong draws.
- Page watch source that hashes the visible text of a page's selected element and keeps a short snippet.
- Watched pages ignore their menus and breadcrumbs, so snippets start with the page's own content.
- Keyword tagging of news items from the rules in `config/sources.yaml`.
- Pipeline that runs every source in isolation, tags news, merges into stored data, and records each source's outcome in `meta.json`.
- Command line (`python -m tracker`) with `--source`, `--dry-run`, and `--log-level`, and the exit codes from SPEC P8.
- First real pipeline run: all six sources succeeded, and its data is committed in `site/data/`.
- Website page structure and mobile-first styles: status header, draws table, changed pages, news filters, and a footer with the disclaimer and data sources.
- Website rendering: the page loads the data files in parallel and fills the last-updated time, the 10 latest draws, recently changed pages, and the news list, with empty and error states for each section.
- News filters by jurisdiction, tag, and search, kept in the URL so a filtered view can be shared, with a count of matching items.
- JavaScript unit tests for the filter and formatting logic, run by Node's built-in test runner through pytest, and in CI.
- Warning banner when any source's data is more than 48 hours old, or when the whole page has stopped updating.
- Every watched page, including the two OINP pages, is now always listed with its jurisdiction, last change, last check, and opening text. Recent changes are marked and listed first.
- Update workflow that runs the pipeline once a day (and on demand), commits changed data, and deploys the site to GitHub Pages.
- Tests that check both workflows against the GitHub Actions rules.
- Favicon and home-screen icon: white "CA" on a red tile.
- Express Entry insights: invitations and rounds so far this year against last year, days since the last round, the average gap between draws, a CRS cut-off trend per program, invitations per year by program since 2015, and the last 12 months by program. Every chart has a summary and a table view.

### Changed
- The pipeline runs once a day instead of every 4 hours.
- The draws table shows the 10 most recent rounds, with a count and a "View more" button that adds 10 more at a time.
- The news list shows the 10 newest matching items, with a "View more" button for the rest. Its count now says how many show out of those that match.
- On phones each Express Entry draw shows as a small card row, so the CRS cut-off is visible without scrolling sideways.
- The page no longer jumps while it loads: the draws keep their space until the table arrives, and all scripts download at once so the data starts loading sooner.
- The footer's data source links are taller, so they are easier to tap and pass the 24 px touch-target check.
- New look in the style of a phone app store, clearly distinct from government websites: rounded cards, large titles, a segmented control and chips for the news filters, and icon tiles for watched pages.
- The header's icon tile is red, to match the new favicon.
- Renamed the site to Canada Immigration Dashboard: the page title and headline, the update workflow (now "Update immigration dashboard"), and the User-Agent sent to official sites.
- The v1 release criteria no longer include a Lighthouse or PageSpeed score.
- README covers setup from scratch: requirements, local setup and checks, running the pipeline and its exit codes, the project layout, adding a source, deploying your own copy, maintenance, and troubleshooting.

[Unreleased]: https://github.com/imran-ahmed377/ca-immigration-dashboard/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/imran-ahmed377/ca-immigration-dashboard/releases/tag/v1.0.0
