# Data Sources

Rules for every source:
- Prefer official feeds and APIs over scraping.
- Check robots.txt and the site's terms before adding a source.
- Save a real response to `tests/fixtures/` and record the verification date below.
- Store only titles, links, dates, and short source-provided summaries.

## Sources

| ID | Name | Type | Status |
|---|---|---|---|
| `ircc_news` | IRCC news releases (Atom) | feed | Verified 2026-12-07 |
| `gc_immigration_topic` | GC news, topic "Immigration and citizenship" (Atom) | feed | Verified 2026-12-07 |
| `ee_draws` | Express Entry rounds JSON | ee_draws | Verified 2026-12-07, field names confirmed |
| `oinp_draws` | OINP draws, from ontario.ca's yearly updates pages, 2025 on, and a saved copy of 2021–2024 | oinp_draws | Verified 2026-12-17 (2025 and 2026 pages), wording recorded below. History copied 2026-12-17 (see notes). Added after 1.0.0 |
| `ircc_high_wage` | Express Entry high-wage occupations page | page_watch | Verified 2026-12-07 |
| `oinp_updates` | 2026 OINP program updates (ontario.ca) | page_watch | Verified and enabled 2026-12-07. The URL changes every year (see notes) |
| `oinp_main` | OINP main page (ontario.ca) | page_watch | Verified and enabled 2026-12-07 |

### Notes per source
- **IRCC / GC news feeds:**
  - Served by the Government of Canada news API at `api.io.canada.ca`, in Atom format.
  - The `publishedDate%3E=` parameter is a lower-bound date filter.
  - `pick=` sets how many items are returned.
  - Entries have `title`, `id`, `link`, `summary`, `updated`, an author, and a `category`, but **no `published` date**. Use `updated` as the publication time.
  - Times carry a Toronto offset, such as `-05:00`, and must be converted to UTC.
  - Summaries are plain text in a `type="html"` element, up to about 800 characters, so they need cleaning and truncating. There is no full article content.
  - The two feeds overlap: an IRCC release appears in both, with the same link. Deduplication by `id` handles this.
  - `api.io.canada.ca` has no `robots.txt` (404 on 2026-12-07).
- **`ee_draws`:**
  - Undocumented JSON behind IRCC's rounds page. Top-level keys are `classes` and `rounds`, and rounds are listed newest first.
  - Confirmed mapping (2026-12-07, 458 rounds). Every value is a string:

    | JSON field | Draw field | Format seen |
    |---|---|---|
    | `drawNumber` | `round` | Digits, except two rounds numbered `"91a"` and `"91b"` |
    | `drawDate` | `date` | `YYYY-MM-DD` |
    | `drawName` | `category` | Free text, e.g. `"Provincial Nominee Program"` |
    | `drawSize` | `invitations` | Digits, with a thousands separator from 1,000 up (`"1,500"`) |
    | `drawCRS` | `crs_cutoff` | Digits |

  - Other fields are ignored: the score distribution (`dd1` to `dd18`), descriptive text, and HTML links (`drawNumberURL`, `mitext`).
  - `round` is stored as text, so rounds `91a` and `91b` stay separate (decided 2026-12-07, SPEC §5.2).
  - The parser also accepts JSON numbers in these fields, in case IRCC stops quoting them. Any other change fails the source (SPEC F2).
  - The file is about 750 KB.
- **`oinp_draws`:**
  - One page per year: `https://www.ontario.ca/page/{year}-ontario-immigrant-nominee-program-updates`. The source reads every year from `first_year` (2025) to the current one, so it picks up a new year's page by itself.
  - Checked on 2026-12-17:
    - The 2015–2019, 2021, 2025 and 2026 pages load.
    - The 2020 and 2022–2024 pages answer every automated request, even slow retries, with a bot check: HTTP 307 with a 1,280-byte challenge page and no `Location`. The project doesn't work around it, which is why the source starts at 2025 (ARCHITECTURE D25). The parser reports such a page as "may have answered with its bot check".
    - The 2027 page doesn't exist yet: HTTP 404. While the current year's page is missing, the source reports no draws for that year.
  - Layout (2025 and 2026 pages): one `<main>`, whose `h1` is "2025 Ontario Immigrant Nominee Program Updates". Months are `h2`. In 2025 and until July 2026, dates are `h3` and each update is an `h4`, with an `id` such as `april23-0` for a draw. From August 2026, each update is an `h3` that starts with its date, such as "December 1: Ontario Workforce Priority Stream: General draw" (`id="dec1-2"`). The "On this page" list (`.toc__wrapper`) and breadcrumbs (`.breadcrumb-container`) are dropped first, as for the page watches.
  - 2025: 19 draws, 10,959 invitations. 2026 (to December 1): 27 draws, 16,614 invitations.
  - Wording of a draw's first sentence: "On April 23, 2026, we issued 539 invitations to apply to candidates who may qualify under the Employer Job Offer: Foreign Worker, International Student or In-Demand Skills streams." Variants seen:
    - "305 targeted invitations", "an additional 72 targeted invitations", "1063" without a comma;
    - a number per stream: "674 invitations … Masters Graduate stream and 244 invitations … PhD Graduate stream", added up to 918;
    - no number at all ("we issued invitations to apply", two draws on June 3, 2025);
    - stream names misspelled or written differently: "nternational Student", "In Demand Skills".
  - Wording of the score cut-offs, one sentence each:
    - 2026, score first: "Candidates with a score of 50 and above received an invitation under the Foreign Worker stream, and 80 and above under the International Student stream."
    - 2025, stream first: "Candidates only received an invitation under the Employer Job Offer: Foreign Worker stream if they had a score of 49 and above, and under the Employer Job Offer: International Student stream if they had a score of 73 and above, …"
    - No stream named, for a draw with one stream: "Candidates with a score of 43 and above received an invitation."
    - Groups: "Candidates in agriculture-related occupations with a score of 35 …", and for the Ontario Workforce Priority stream one cut-off per TEER range: "Candidates with a score of 89 and a job offer in one of the following TEER 0–3 … codes received an invitation to apply".
  - June 3, 2025: the scores of the healthcare draw sit under the next heading, "Health occupations". Several 2025 draws give no score at all.
  - Sections that aren't draws, and are skipped: nomination allocations, program changes, the "2024 OINP results", and notices such as "No further invitations will be issued". The June 25, 2026 redesign replaced the eight earlier streams with the Ontario Workforce Priority stream.
  - The `oinp_updates` page watch reads the current year's page too.
  - **History, 2021–2024** (`config/oinp_history.json`, named by the source's `history` key, ARCHITECTURE D28):
    - Where it comes from: Ontario's "Invitations to apply to the OINP" page (published May 11, 2021, last updated December 1, 2026), which lists every draw since May 2021 in one table per year and stream. The site's owner copied its tables by hand on 2026-12-17, because the yearly updates pages of 2022–2024 refuse automated requests. The project hasn't fetched that page, so its URL isn't recorded here. The copy itself isn't kept in the repository.
    - Converted one table row to one draw: the date, the invitations, the stream, and a cut-off from "N and above". "N/A" (draws for the Economic Mobility Pathways Project, among others) gives no cut-off. An Entrepreneur row gives a range, such as "137 to 162", and its cut-off is the lowest, 137. The title is the stream's name and the row's note, such as "Employer Job Offer: Foreign Worker stream: Targeted draw for skilled trades occupations", or "Entrepreneur stream draw" for the Entrepreneur rows, which have no note. The "profiles created" date range isn't kept. Each draw links to its year's updates page.
    - The copy's 2025 and 2026 rows aren't used, because the yearly pages give those draws.
    - 157 draws, 55,534 invitations: 2021 7,526 (38 draws, from May 11), 2022 8,805 (37), 2023 17,179 (45), 2024 22,024 (37). 35 draws have no cut-off. Every draw has a number of invitations. `tests/test_oinp_draws.py` checks these totals, so an edit to the file must update them too.
    - Rows are kept as copied, even where they don't add up to the yearly totals that the same page prints above its tables. All of 2024 matches; these five don't:

      | Year | Stream | Rows | Page's total | Likely why |
      |---|---|---:|---:|---|
      | 2021 | Foreign Worker | 2,899 | 2,866 | 33 more: the December 7, 2021 Regional Immigration Pilot row |
      | 2022 | International Student | 2,258 | 1,812 | 446 more: the two June 1, 2022 rows (217 and 229) |
      | 2022 | In-Demand Skills | 580 | 523 | 57 more: the May 4, 2022 row |
      | 2022 | Entrepreneur | 98 | 99 | 1 fewer; no row explains it |
      | 2023 | Foreign Worker | 6,869 | 6,456 | 413 more: likely the May 9, 2023 skilled trades row (400) and the December 5, 2023 Economic Mobility Pathways Project row (13) |

    - Dropped: a July 16, 2024 row (424 invitations, score 81, health occupations) in the 2023 In-Demand Skills table. It repeats the 2024 International Student health draw, and the table's other four rows add up exactly to the 2023 total of 1,069.
- **Page watches:**
  - canada.ca and ontario.ca pages put content in `<main>`. Both watched pages have exactly one `<main>` (2026-12-07).
  - Two downloads a minute apart gave the same hash of the `<main>` text.
  - `ignore_selectors` drop navigation inside `<main>`, so that snippets start with the page's own content (2026-12-07): the section menu and next-page link on canada.ca (`nav.gc-subway`, `nav.gc-subway-pagination`), and the breadcrumbs and "On this page" list on ontario.ca (`.breadcrumb-container`, `.toc__wrapper`). Edits to those menus no longer count as changes.
  - Changing a watch's `selector` or `ignore_selectors` changes its hash, so the next run reports that page as changed once.
  - Inside `<main>`, the canada.ca "Page details" date and the ontario.ca "Updated:" line change only when the page is edited.
  - Outside `<main>`, canada.ca pages have a monitoring script that changes on every request. Hashing a whole page would report a change on every run.
  - **`oinp_updates` changes URL every year.** ontario.ca publishes a separate page for each year, such as `/page/2026-ontario-immigrant-nominee-program-updates`, and lists earlier years at the bottom. The URL must be updated when the 2027 page appears.
    - `oinp_main` watches the main OINP page, whose "Review program updates" link points to the current year's page. Watches hash only text, and the link text has no year, so the switch shows up only if ontario.ca also changes the page's "Updated:" date, as it usually does when a page is edited.
    - **Every January**, check the link on the main OINP page. When it points to the new year's page, verify that page, update the `oinp_updates` URL in `config/sources.yaml` and in this file, and add a verification-log row. The first run on the new URL records a fresh baseline.
  - ontario.ca's `robots.txt` sets `Crawl-delay: 1`, which the client's limit of one request per second per host meets. Neither site's `robots.txt` blocks the watched paths.
- **Terms of use (checked 2026-12-07):**
  - canada.ca: non-commercial reproduction is allowed if the source is named, the copy is accurate, and it isn't presented as official or endorsed.
  - ontario.ca: non-commercial reproduction is allowed if credit is given, Crown copyright is acknowledged, and the original content isn't changed.
  - If false-positive changes appear (e.g. timestamps or rotating banners), add the noisy elements to `ignore_selectors` and note them here.

## `config/sources.yaml`
```yaml
# Registry of all data sources. Validated by tracker/config.py at startup.
# Adding a feed or watched page should only require a new entry here.
user_agent: "CanadaImmigrationDashboard/1.0 (+https://github.com/imran-ahmed377/ca-immigration-dashboard)"

sources:
  - id: ircc_news
    name: IRCC news releases
    type: feed
    jurisdiction: federal
    url: "https://api.io.canada.ca/io-server/gc/news/en/v2?dept=departmentofcitizenshipandimmigration&sort=publishedDate&orderBy=desc&publishedDate%3E=2021-07-23&pick=50&format=atom"
    enabled: true

  - id: gc_immigration_topic
    name: Government of Canada immigration news
    type: feed
    jurisdiction: federal
    url: "https://api.io.canada.ca/io-server/gc/news/en/v2?topic=immigrationandcitizenship&sort=publishedDate&orderBy=desc&publishedDate%3E=2021-10-25&pick=100&format=atom"
    enabled: true

  - id: ee_draws
    name: Express Entry rounds of invitations
    type: ee_draws
    jurisdiction: federal
    url: "https://www.canada.ca/content/dam/ircc/documents/json/ee_rounds_123_en.json"
    enabled: true

  # One page per year; {year} runs from first_year to the current year.
  - id: oinp_draws
    name: OINP draws
    type: oinp_draws
    jurisdiction: ontario
    url: "https://www.ontario.ca/page/{year}-ontario-immigrant-nominee-program-updates"
    first_year: 2025
    # The draws of 2021 to 2024, whose pages refuse automated requests (docs/DATA_SOURCES.md).
    history: config/oinp_history.json
    enabled: true

  - id: ircc_high_wage
    name: Express Entry high-wage occupations list
    type: page_watch
    jurisdiction: federal
    url: "https://www.canada.ca/en/immigration-refugees-citizenship/services/immigrate-canada/express-entry/check-score/high-wage.html"
    selector: "main"
    ignore_selectors: ["nav.gc-subway", "nav.gc-subway-pagination"]
    enabled: true

  - id: oinp_updates
    name: OINP program updates
    type: page_watch
    jurisdiction: ontario
    url: "https://www.ontario.ca/page/2026-ontario-immigrant-nominee-program-updates"
    selector: "main"
    ignore_selectors: [".breadcrumb-container", ".toc__wrapper"]
    enabled: true

  - id: oinp_main
    name: OINP main page
    type: page_watch
    jurisdiction: ontario
    url: "https://www.ontario.ca/page/ontario-immigrant-nominee-program-oinp"
    selector: "main"
    ignore_selectors: [".breadcrumb-container", ".toc__wrapper"]
    enabled: true

# Keyword rules for tagging news (whole-word, case-insensitive, title + summary).
tagging:
  express-entry: ["express entry", "comprehensive ranking system", "CRS", "invitations to apply"]
  pnp: ["provincial nominee", "PNP"]
  oinp: ["OINP", "Ontario Immigrant Nominee"]
  pgwp: ["post-graduation work permit", "PGWP"]
  study-permit: ["study permit", "international students"]
  work-permit: ["work permit", "LMIA", "temporary foreign worker"]
  citizenship: ["citizenship"]
  family: ["sponsorship", "spousal", "parents and grandparents"]
  levels-plan: ["levels plan", "immigration levels"]
  fees: ["fee", "fees"]
```

## Links on the website
The draws section and the footer of `site/index.html` link to official pages for people to read. The pipeline never fetches these. They are kept by hand, so add a footer link when you add a source.

| Link | Where | Verified |
|---|---|---|
| IRCC newsroom: `https://www.canada.ca/en/immigration-refugees-citizenship/news.html` | footer | 2026-12-07 |
| Government of Canada immigration news: same URL as `gc_immigration_topic` | footer | as a source |
| Express Entry rounds of invitations: `https://www.canada.ca/en/immigration-refugees-citizenship/corporate/mandate/policies-operational-instructions-agreements/ministerial-instructions/express-entry-rounds.html` | draws section, footer | 2026-12-07 |
| High-wage occupations: same URL as `ircc_high_wage` | footer | as a source |
| OINP: same URL as `oinp_main` | footer | as a source |

## v2 candidates (not yet verified)
- Canada Gazette Part I and II RSS feeds, for regulatory changes that often appear before they take effect
- Other provinces' PNP update pages (BC PNP, AAIP, SINP, MPNP, NSNP, etc.)
- IRCC processing times (the page loads its data from a JSON file; find it with browser dev tools)
- Ontario newsroom feed for the Ministry of Labour, Immigration, Training and Skills Development

## Verification log
| Date | Source | What was checked | By |
|---|---|---|---|
| 2026-10-19 | ee_draws | File exists with a `rounds` array | initial research |
| 2026-12-07 | ircc_news | Atom feed loads (50 entries); fields and robots.txt checked; fixture saved | Claude |
| 2026-12-07 | gc_immigration_topic | Atom feed loads (100 entries); fields checked; fixture saved | Claude |
| 2026-12-07 | ee_draws | Field names and value formats confirmed against 458 rounds; fixture saved | Claude |
| 2026-12-07 | ircc_high_wage | Page loads; one `<main>`; hash stable across two downloads; robots.txt and terms checked; excerpt saved | Claude |
| 2026-12-07 | oinp_updates | URL found and confirmed; one `<main>`; hash stable across two downloads; robots.txt and terms checked; excerpt saved; enabled | Claude |
| 2026-12-07 | oinp_main | Page loads; one `<main>`; hash stable across two downloads; links to the 2026 updates page; excerpt saved; enabled | Claude |
| 2026-12-07 | IRCC newsroom (site link) | Page loads; its news list comes from the same api.io.canada.ca feeds as `ircc_news` | Claude |
| 2026-12-07 | Express Entry rounds page (site link) | HTTP 200 with no redirect; lists every round with date, type, invitations, and CRS cut-off | Claude |
| 2026-12-17 | oinp_draws | Yearly pages 2015–2027 requested: 2015–2019, 2021, 2025 and 2026 load; 2020 and 2022–2024 give a bot check; 2027 is a 404. Every draw on the 2025 and 2026 pages read and totals checked against the text; excerpts saved | Claude |
| 2026-12-22 | oinp_draws (history) | The owner's copy of the "Invitations to apply to the OINP" tables (2026-12-17) converted to `config/oinp_history.json`; row totals checked against the page's yearly totals, five differences recorded; one misplaced row dropped | Claude |
