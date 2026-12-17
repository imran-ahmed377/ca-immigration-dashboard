# Test fixtures

Real responses from each source, used by the parser tests in place of the network.
They are stored byte for byte (`.gitattributes` turns off line-ending conversion here).

| File | Source ID | Saved | Content |
|---|---|---|---|
| `ircc_news.xml` | `ircc_news` | 2026-12-07 | Complete Atom response, 50 entries |
| `gc_immigration_topic.xml` | `gc_immigration_topic` | 2026-12-07 | Complete Atom response, 100 entries |
| `ee_draws.json` | `ee_draws` | 2026-12-07 | Complete JSON response, 458 rounds |
| `ircc_high_wage.html` | `ircc_high_wage` | 2026-12-07 | Excerpt (see below) |
| `oinp_updates.html` | `oinp_updates` | 2026-12-07 | Excerpt (see below) |
| `oinp_main.html` | `oinp_main` | 2026-12-07 | Excerpt (see below) |
| `oinp_draws_2025.html` | `oinp_draws` | 2026-12-17 | Draws excerpt (see below), 2025 page |
| `oinp_draws_2026.html` | `oinp_draws` | 2026-12-17 | Draws excerpt (see below), 2026 page |

The URLs are in `config/sources.yaml`. Verification notes are in `docs/DATA_SOURCES.md`.

## Excerpts
The feeds contain only titles, links, dates, and short summaries, so they are saved whole.
The web pages are cut down, because the project doesn't keep copies of full pages:
- Only the first ~1,200 and last ~400 characters of text inside `<main>` are kept. Elements left empty are removed.
- Everything outside `<main>`, including `<head>` and scripts, is kept as served.
- BeautifulSoup re-serialized the HTML, so markup details such as attribute quoting may differ from the original.

The OINP draws excerpts keep what the parser reads instead, in a minimal page:
- Only `<main>` is kept, without scripts, images, comments, or attributes other than `id`, `href` and the two navigation classes the parser removes.
- Every draw section is whole, except that each list keeps its first 2 items. Every other section keeps its heading and its first paragraph or list.
- Both excerpts parse to the same draws as the full pages did on 2026-12-17.

Each excerpt starts with an HTML comment that records its source URL and date.

## Credits
- canada.ca content: Government of Canada. Reproduced for non-commercial purposes; not an official version.
- ontario.ca content: © King's Printer for Ontario, 2026.

## Updating a fixture
Saving a new response uses the network, so ask first. Keep the same file name, update the
table above, and add a row to the verification log in `docs/DATA_SOURCES.md`.
