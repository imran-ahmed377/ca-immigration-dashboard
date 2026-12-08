# 🇨🇦 Canada Immigration Tracker

An automatically updated website that collects official Canadian immigration
updates in one place: IRCC news, Express Entry draws, and changes to key program
pages like Ontario's OINP.

**Live site:** https://imran-ahmed377.github.io/ca-immigration-dashboard/

> ⚠️ Not legal or immigration advice. Always confirm on the official source,
> which is linked from every item.

## How it works
Every 4 hours, a GitHub Actions workflow:
1. runs a Python pipeline that fetches official feeds and pages,
2. saves normalized JSON in `site/data/`,
3. commits any changes,
4. redeploys the static site to GitHub Pages.

Details: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Local development
```bash
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m tracker                                     # fetch data
python -m http.server 8000 --directory site           # open http://localhost:8000
pytest && ruff check . && mypy src/                   # quality checks (JS tests need Node 22+)
```

## Deploying your own copy
1. Fork or clone this repo and push it to GitHub.
2. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
3. Edit `user_agent` in `config/sources.yaml` to point at your repo.
4. **Actions → Update immigration tracker → Run workflow** to do the first run.
5. If the commit step fails with a 403, check **Settings → Actions → General → Workflow permissions**.

Scheduled workflows in public repos are disabled after 60 days without repository activity. Re-enable the workflow from the Actions tab if that happens.

## Yearly maintenance
Every January, Ontario starts a new OINP updates page. Update the `oinp_updates` URL as described in
[`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) ("Page watches").

## Data sources
See [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md). Content belongs to its
publishers; this site stores only titles, links, dates, and short summaries.

## Contributing
Read [`docs/SPEC.md`](docs/SPEC.md) and [`docs/TASKS.md`](docs/TASKS.md).
Commits follow [Conventional Commits](https://www.conventionalcommits.org/).

## License
[MIT](LICENSE)
