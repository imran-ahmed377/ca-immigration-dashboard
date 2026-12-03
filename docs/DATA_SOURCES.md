# Data Sources

Rules for every source:
- Prefer official feeds and APIs over scraping.
- Check robots.txt and the site's terms before adding a source.
- Save a real response to `tests/fixtures/` and record the verification date below.
- Store only titles, links, dates, and short source-provided summaries.

## v1 sources

| ID | Name | Type | Status |
|---|---|---|---|
| `ircc_news` | IRCC news releases (Atom) | feed | URL seen in public feed directories 2026-10-19; re-verify in TASKS 2.1 |
| `gc_immigration_topic` | GC news, topic "Immigration and citizenship" (Atom) | feed | Same as above |
| `ee_draws` | Express Entry rounds JSON | ee_draws | File confirmed to exist 2026-10-19; field names UNVERIFIED |
| `ircc_high_wage` | Express Entry high-wage occupations page | page_watch | URL taken from IRCC's Oct 16, 2026 news release |
| `oinp_updates` | OINP program updates (ontario.ca) | page_watch | URL TODO; disabled until confirmed |

### Notes per source
- **IRCC / GC news feeds:**
  - Served by the Government of Canada news API at `api.io.canada.ca`, in Atom format.
  - The `publishedDate%3E=` parameter is a lower-bound date filter.
  - `pick=` sets how many items are returned.
- **`ee_draws`:**
  - Undocumented JSON behind IRCC's rounds page, with a top-level `rounds` array.
  - Expected fields per round, to be **confirmed against the live file in TASKS 2.1**: `drawNumber`, `drawDate`, `drawName`, `drawSize`, `drawCRS`.
  - Numbers may arrive as strings with thousands separators (e.g. `"5,000"`).
  - Record the confirmed mapping here once verified.
- **Page watches:**
  - canada.ca and ontario.ca pages put content in `<main>`.
  - If false-positive changes appear (e.g. timestamps or rotating banners), add the noisy elements to `ignore_selectors` and note them here.

## `config/sources.yaml` (initial version)
```yaml
# Registry of all data sources. Validated by tracker/config.py at startup.
# Adding a feed or watched page should only require a new entry here.
user_agent: "CanadaImmigrationTracker/1.0 (+https://github.com/YOUR_USERNAME/canada-immigration-tracker)"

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

  - id: ircc_high_wage
    name: Express Entry high-wage occupations list
    type: page_watch
    jurisdiction: federal
    url: "https://www.canada.ca/en/immigration-refugees-citizenship/services/immigrate-canada/express-entry/check-score/high-wage.html"
    selector: "main"
    ignore_selectors: []
    enabled: true

  - id: oinp_updates
    name: OINP program updates
    type: page_watch
    jurisdiction: ontario
    url: "TODO: confirm the current ontario.ca OINP program updates page URL"
    selector: "main"
    ignore_selectors: []
    enabled: false   # enable after the URL is confirmed (TASKS 2.1)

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

## v2 candidates (not yet verified)
- Canada Gazette Part I and II RSS feeds, for regulatory changes that often appear before they take effect
- Other provinces' PNP update pages (BC PNP, AAIP, SINP, MPNP, NSNP, etc.)
- IRCC processing times (the page loads its data from a JSON file; find it with browser dev tools)
- Ontario newsroom feed for the Ministry of Labour, Immigration, Training and Skills Development

## Verification log
| Date | Source | What was checked | By |
|---|---|---|---|
| 2026-10-19 | ee_draws | File exists with a `rounds` array | initial research |