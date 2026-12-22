"""Tests for running all sources together, using the real config and saved responses."""

import dataclasses
import datetime as dt
import json
import logging
from collections.abc import Mapping
from pathlib import Path

import pytest

from tracker.config import YEAR_PLACEHOLDER, Config, SourceConfig, SourceType, load_config
from tracker.errors import FetchError, ValidationError
from tracker.http import HttpClient
from tracker.models import NewsItem, PageWatch, SourceStatus, Status
from tracker.pipeline import run
from tracker.sources import FETCHERS
from tracker.sources.base import Fetcher, SourceResult
from tracker.storage import DataFile, Storage

FIXTURES = Path(__file__).parent / "fixtures"
REPO_ROOT = Path(__file__).parents[1]
SCHEMAS_DIR = REPO_ROOT / "schemas"


def _repo_config() -> Config:
    """Load the real config, with the OINP history's path made absolute.

    The pipeline runs from the repository root, where the configured relative path works;
    an absolute one lets the tests run from any folder.
    """
    config = load_config(REPO_ROOT / "config" / "sources.yaml")
    sources = tuple(
        dataclasses.replace(source, history=str(REPO_ROOT / source.history))
        if source.history is not None
        else source
        for source in config.sources
    )
    return dataclasses.replace(config, sources=sources)


CONFIG = _repo_config()
NOW = dt.datetime(2026, 12, 7, 12, 0, tzinfo=dt.UTC)
LATER = NOW + dt.timedelta(hours=4)
# Before LATER, a saved news item turns 365 days old (13:09 UTC) and retention drops it, so
# runs that expect nothing to change use this time instead.
QUIET_LATER = NOW + dt.timedelta(hours=1)
NOW_TEXT = "2026-12-07T12:00:00Z"
LATER_TEXT = "2026-12-07T16:00:00Z"

# NOW falls in 2026, so the oinp_draws source reads the pages of 2025 and 2026.
OINP_YEARS = (2025, 2026)
# The draws on those two pages, and the saved draws of earlier years.
OINP_PAGE_DRAWS = 19 + 27
OINP_HISTORY_DRAWS = len(
    json.loads((REPO_ROOT / "config" / "oinp_history.json").read_text(encoding="utf-8"))["draws"]
)


def _saved_responses() -> dict[str, bytes | Exception]:
    """Return the saved response for every URL the configured sources request at NOW.

    The oinp_updates page watch reads the 2026 OINP page too, and gets the same response.
    """
    responses: dict[str, bytes | Exception] = {
        source.url: next(FIXTURES.glob(f"{source.id}.*")).read_bytes()
        for source in CONFIG.sources
        if source.type is not SourceType.OINP_DRAWS
    }
    for source in CONFIG.sources:
        if source.type is SourceType.OINP_DRAWS:
            for year in OINP_YEARS:
                url = source.url.replace(YEAR_PLACEHOLDER, str(year))
                responses[url] = (FIXTURES / f"oinp_draws_{year}.html").read_bytes()
    return responses


# The saved response for each URL the configured sources request.
RESPONSES = _saved_responses()
# The yearly OINP pages, oldest first.
OINP_URLS = [
    source.url.replace(YEAR_PLACEHOLDER, str(year))
    for source in CONFIG.sources
    if source.type is SourceType.OINP_DRAWS
    for year in OINP_YEARS
]


def _url(source_id: str) -> str:
    """Return the configured URL of a source."""
    return next(source.url for source in CONFIG.sources if source.id == source_id)


class FakeHttp:
    """Stand-in for `HttpClient` that serves saved responses and records requested URLs."""

    def __init__(self, responses: Mapping[str, bytes | Exception]) -> None:
        """Serve each URL's response, raising it if it is an exception."""
        self.responses = responses
        self.urls: list[str] = []

    def get(self, url: str) -> bytes:
        """Record the URL, then return or raise its response."""
        self.urls.append(url)
        response = self.responses[url]
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def storage(tmp_path: Path) -> Storage:
    """Provide storage in an empty temporary data folder."""
    return Storage(tmp_path / "data", SCHEMAS_DIR)


def _run(
    storage: Storage,
    now: dt.datetime = NOW,
    *,
    responses: Mapping[str, bytes | Exception] = RESPONSES,
    config: Config = CONFIG,
    fetchers: Mapping[SourceType, Fetcher] = FETCHERS,
    only: frozenset[str] | None = None,
    dry_run: bool = False,
) -> tuple[dict[str, SourceStatus], FakeHttp]:
    """Run the pipeline, and return each source's status by ID and the fake client."""
    http = FakeHttp(responses)
    statuses = run(
        config,
        storage,
        http,  # type: ignore[arg-type]
        now=now,
        run_id="local",
        only=only,
        dry_run=dry_run,
        fetchers=fetchers,
    )
    return {status.id: status for status in statuses}, http


def _failing(source_id: str, error: Exception) -> dict[str, bytes | Exception]:
    """Return the saved responses, with one source's URL raising `error`."""
    return RESPONSES | {_url(source_id): error}


def _bytes(file: DataFile, data_dir: Path) -> bytes:
    """Read a data file's exact bytes."""
    return (data_dir / f"{file}.json").read_bytes()


def _document(storage: Storage, file: DataFile) -> dict[str, object]:
    """Load a data file, which also validates it."""
    document = storage.load(file)
    assert document is not None
    return document


# The main scenario: one source fails


def test_run_one_failing_source_keeps_its_data_and_last_success(
    storage: Storage, tmp_path: Path
) -> None:
    """A failed source is recorded, keeps its stored draws, and keeps its last success time.

    Every other source is updated, and every file stays valid (SPEC P4, §5.4, §7).
    """
    _run(storage, NOW)
    draws_before = _bytes(DataFile.DRAWS, tmp_path / "data")

    statuses, _ = _run(storage, LATER, responses=_failing("ee_draws", FetchError("HTTP 503")))

    assert statuses["ee_draws"] == SourceStatus(
        id="ee_draws",
        status=Status.ERROR,
        items_fetched=0,
        new_items=0,
        error="HTTP 503",
        last_success_at=NOW,
    )
    assert _bytes(DataFile.DRAWS, tmp_path / "data") == draws_before
    others = [status for source_id, status in statuses.items() if source_id != "ee_draws"]
    assert {(s.status, s.last_success_at) for s in others} == {(Status.OK, LATER)}

    meta = _document(storage, DataFile.META)
    assert meta["sources"][2] == {
        "id": "ee_draws",
        "status": "error",
        "items_fetched": 0,
        "new_items": 0,
        "error": "HTTP 503",
        "last_success_at": NOW_TEXT,
    }
    for file in DataFile:
        _document(storage, file)


def test_run_unexpected_exception_is_contained(
    storage: Storage, caplog: pytest.LogCaptureFixture
) -> None:
    """A bug in one source is logged in full, but meta.json gets only its type."""

    def broken(source: SourceConfig, http: HttpClient, now: dt.datetime) -> SourceResult:
        """Fail the way a programming error would."""
        raise RuntimeError("object at 0x7f00 is broken")

    fetchers = dict(FETCHERS) | {SourceType.PAGE_WATCH: broken}

    with caplog.at_level(logging.ERROR):
        statuses, _ = _run(storage, fetchers=fetchers)

    assert statuses["oinp_main"].error == "Unexpected error (RuntimeError)"
    assert statuses["ircc_news"].status is Status.OK
    assert "object at 0x7f00 is broken" in caplog.text


def test_run_every_source_failing_still_writes_status(storage: Storage) -> None:
    """With nothing fetched, the files are still valid and meta.json says what went wrong."""
    responses = {url: FetchError("down") for url in RESPONSES}

    statuses, _ = _run(storage, responses=responses)

    assert {status.status for status in statuses.values()} == {Status.ERROR}
    assert _document(storage, DataFile.NEWS)["items"] == []
    errors = [s["error"] for s in _document(storage, DataFile.META)["sources"]]
    assert errors == ["down"] * len(CONFIG.sources)


def test_run_meta_time_is_always_the_latest_run(storage: Storage) -> None:
    """Even when nothing in meta.json changed, its time moves to the latest run (SPEC §5)."""
    responses = {url: FetchError("down") for url in RESPONSES}
    _run(storage, NOW, responses=responses)

    _run(storage, LATER, responses=responses)

    assert _document(storage, DataFile.META)["generated_at"] == LATER_TEXT


# Counting


def test_run_first_run_counts_what_each_source_fetched(storage: Storage) -> None:
    """Every response is parsed, and each record is counted once."""
    statuses, _ = _run(storage)

    fetched = {source_id: status.items_fetched for source_id, status in statuses.items()}
    assert fetched == {
        "ircc_news": 50,
        "gc_immigration_topic": 100,
        "ee_draws": 458,
        "oinp_draws": OINP_PAGE_DRAWS + OINP_HISTORY_DRAWS,
        "ircc_high_wage": 1,
        "oinp_updates": 1,
        "oinp_main": 1,
    }


def test_run_first_run_counts_only_kept_and_unseen_records_as_new(storage: Storage) -> None:
    """New items match what was stored: shared news counts once, and too-old news never."""
    statuses, _ = _run(storage)

    news = _document(storage, DataFile.NEWS)["items"]
    assert statuses["ircc_news"].new_items + statuses["gc_immigration_topic"].new_items == len(news)
    assert statuses["gc_immigration_topic"].new_items < 100 - 50
    assert statuses["ee_draws"].new_items == 458
    assert statuses["oinp_updates"].new_items == 0


def test_run_repeat_with_same_responses_finds_nothing_new(storage: Storage, tmp_path: Path) -> None:
    """A quiet run adds nothing, and the files of news and draws stay byte-identical."""
    _run(storage, NOW)
    unchanged = (DataFile.NEWS, DataFile.DRAWS, DataFile.OINP_DRAWS)
    before = {file: _bytes(file, tmp_path / "data") for file in unchanged}

    statuses, _ = _run(storage, QUIET_LATER)

    assert {status.new_items for status in statuses.values()} == {0}
    after = {file: _bytes(file, tmp_path / "data") for file in before}
    assert after == before


def test_run_changed_page_counts_as_new(storage: Storage) -> None:
    """An edited watched page is reported as a change and counted."""
    _run(storage, NOW)
    edited = RESPONSES[_url("oinp_updates")]
    assert isinstance(edited, bytes)
    edited = edited.replace(b"Updated: December 04, 2026", b"Updated: December 08, 2026")

    statuses, _ = _run(storage, LATER, responses=RESPONSES | {_url("oinp_updates"): edited})

    assert statuses["oinp_updates"].new_items == 1
    pages = {page["id"]: page for page in _document(storage, DataFile.WATCHES)["pages"]}
    assert pages["oinp_updates"]["last_changed_at"] == LATER_TEXT


# Config changes


def test_run_disabled_source_is_skipped_without_a_request(storage: Storage) -> None:
    """A disabled source isn't fetched, and keeps its data and last success time."""
    _run(storage, NOW)
    sources = tuple(
        dataclasses.replace(s, enabled=False) if s.id == "ircc_high_wage" else s
        for s in CONFIG.sources
    )

    statuses, http = _run(storage, LATER, config=dataclasses.replace(CONFIG, sources=sources))

    assert statuses["ircc_high_wage"].status is Status.SKIPPED
    assert statuses["ircc_high_wage"].last_success_at == NOW
    assert _url("ircc_high_wage") not in http.urls
    pages = {page["id"]: page for page in _document(storage, DataFile.WATCHES)["pages"]}
    assert pages["ircc_high_wage"]["last_checked_at"] == NOW_TEXT


def test_run_removed_page_source_drops_its_page(storage: Storage) -> None:
    """A watched page leaves the site, and meta.json, once its source leaves the config."""
    _run(storage, NOW)
    sources = tuple(s for s in CONFIG.sources if s.id != "oinp_main")

    _run(storage, LATER, config=dataclasses.replace(CONFIG, sources=sources))

    assert "oinp_main" not in {p["id"] for p in _document(storage, DataFile.WATCHES)["pages"]}
    assert "oinp_main" not in {s["id"] for s in _document(storage, DataFile.META)["sources"]}


def test_run_without_draws_source_leaves_draws_file_alone(storage: Storage) -> None:
    """draws.json needs a source URL, so it isn't written while no ee_draws source exists."""
    sources = tuple(s for s in CONFIG.sources if s.type is not SourceType.EE_DRAWS)

    _run(storage, config=dataclasses.replace(CONFIG, sources=sources))

    assert storage.load(DataFile.DRAWS) is None
    assert storage.load(DataFile.NEWS) is not None


def test_run_failing_oinp_page_keeps_stored_oinp_draws(storage: Storage, tmp_path: Path) -> None:
    """If one yearly page fails, no OINP draw is replaced or lost (SPEC P4)."""
    _run(storage, NOW)
    before = _bytes(DataFile.OINP_DRAWS, tmp_path / "data")
    failing = RESPONSES | {OINP_URLS[0]: FetchError("HTTP 503")}

    statuses, _ = _run(storage, LATER, responses=failing)

    assert (statuses["oinp_draws"].status, statuses["oinp_draws"].new_items) == (Status.ERROR, 0)
    assert _bytes(DataFile.OINP_DRAWS, tmp_path / "data") == before


def test_run_successful_oinp_run_replaces_stored_oinp_draws(storage: Storage) -> None:
    """The yearly pages hold the whole history, so a draw they no longer list goes away."""
    stored = _document_with_old_oinp_draw()
    storage.write_all({DataFile.OINP_DRAWS: stored})

    statuses, _ = _run(storage)

    ids = [draw["id"] for draw in _document(storage, DataFile.OINP_DRAWS)["draws"]]
    assert "2025-01-02-removed-draw" not in ids
    assert len(ids) == OINP_PAGE_DRAWS + OINP_HISTORY_DRAWS
    assert statuses["oinp_draws"].new_items == OINP_PAGE_DRAWS + OINP_HISTORY_DRAWS


def test_run_without_oinp_source_leaves_oinp_file_alone(storage: Storage) -> None:
    """Without an oinp_draws source, its file is neither written nor emptied."""
    sources = tuple(s for s in CONFIG.sources if s.type is not SourceType.OINP_DRAWS)
    storage.write_all({DataFile.OINP_DRAWS: _document_with_old_oinp_draw()})

    _run(storage, config=dataclasses.replace(CONFIG, sources=sources))

    assert _document(storage, DataFile.OINP_DRAWS) == _document_with_old_oinp_draw()


def _document_with_old_oinp_draw() -> dict[str, object]:
    """Return an oinp_draws.json document holding one draw the saved pages don't list."""
    draw = {
        "id": "2025-01-02-removed-draw",
        "date": "2025-01-02",
        "title": "Removed draw",
        "url": "https://example.com/oinp",
        "invitations": 10,
        "streams": ["foreign-worker"],
        "cutoffs": [],
    }
    return {"generated_at": NOW_TEXT, "draws": [draw]}


# Options


def test_run_only_selected_sources_run_and_others_keep_their_data(storage: Storage) -> None:
    """Sources left out of `only` are skipped, keep their last success, and aren't fetched."""
    _run(storage, NOW)

    statuses, http = _run(storage, LATER, only=frozenset({"ee_draws"}))

    assert http.urls == [_url("ee_draws")]
    assert statuses["ee_draws"].last_success_at == LATER
    assert statuses["ircc_news"].status is Status.SKIPPED
    assert statuses["ircc_news"].last_success_at == NOW


def test_run_dry_run_validates_without_writing(storage: Storage, tmp_path: Path) -> None:
    """A dry run fetches and checks everything, but leaves the data folder untouched."""
    statuses, http = _run(storage, dry_run=True)

    assert set(http.urls) == set(RESPONSES)
    assert {status.status for status in statuses.values()} == {Status.OK}
    assert not (tmp_path / "data").exists()


def test_run_dry_run_still_rejects_invalid_output(storage: Storage, tmp_path: Path) -> None:
    """Validation runs in a dry run too, so it fails the same way a real run would."""

    def unsafe(source: SourceConfig, http: HttpClient, now: dt.datetime) -> SourceResult:
        """Return a page that the watches schema rejects."""
        page = PageWatch(
            source.id, "Page", "javascript:x", source.jurisdiction, "a" * 64, now, None, False, "x"
        )
        return SourceResult(pages=(page,))

    with pytest.raises(ValidationError, match="watches.json is invalid"):
        _run(storage, dry_run=True, fetchers=dict(FETCHERS) | {SourceType.PAGE_WATCH: unsafe})


# Output


def test_run_news_is_tagged_with_config_rules(storage: Storage) -> None:
    """Tagging happens on the way into news.json."""
    _run(storage)

    first = _document(storage, DataFile.NEWS)["items"][0]
    assert "levels-plan" in first["tags"]


def test_run_meta_lists_sources_in_config_order(storage: Storage) -> None:
    """meta.json has one entry per configured source, plus the run's ID and time."""
    _run(storage)

    meta = _document(storage, DataFile.META)
    assert [source["id"] for source in meta["sources"]] == [s.id for s in CONFIG.sources]
    assert (meta["run_id"], meta["generated_at"]) == ("local", NOW_TEXT)


def test_run_invalid_output_writes_nothing(storage: Storage, tmp_path: Path) -> None:
    """If any record breaks a schema, the run fails before touching the data folder (P5)."""
    bad = NewsItem(
        id="0" * 16,
        source_id="ircc_news",
        source_name="IRCC",
        jurisdiction=CONFIG.sources[0].jurisdiction,
        title="Bad link",
        url="javascript:alert(1)",
        published_at=NOW,
        first_seen_at=NOW,
    )

    def unsafe(source: SourceConfig, http: HttpClient, now: dt.datetime) -> SourceResult:
        """Return a record that the news schema rejects."""
        return SourceResult(news=(bad,))

    with pytest.raises(ValidationError, match="news.json is invalid"):
        _run(storage, fetchers=dict(FETCHERS) | {SourceType.FEED: unsafe})

    assert not (tmp_path / "data").exists()


def test_run_output_is_deterministic(tmp_path: Path) -> None:
    """Two separate runs on the same input write byte-identical files."""
    outputs = []
    for name in ("first", "second"):
        storage = Storage(tmp_path / name, SCHEMAS_DIR)
        _run(storage)
        outputs.append({file: (tmp_path / name / f"{file}.json").read_bytes() for file in DataFile})

    assert outputs[0] == outputs[1]
    assert json.loads(outputs[0][DataFile.META])["generated_at"] == NOW_TEXT
