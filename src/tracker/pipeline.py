"""Run every source in isolation and record the outcome of each in `meta.json`."""

import dataclasses
import datetime as dt
import logging
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from tracker.config import Config, SourceConfig, SourceType
from tracker.errors import TrackerError
from tracker.http import HttpClient
from tracker.models import SourceStatus, Status
from tracker.sources import FETCHERS
from tracker.sources.base import Fetcher, SourceResult
from tracker.storage import (
    DataFile,
    JsonObject,
    Storage,
    build_document,
    merge_draws,
    merge_news,
    merge_pages,
    sort_oinp_draws,
)
from tracker.tagging import Tagger

type StoredFiles = Mapping[DataFile, JsonObject | None]

# Where each data file keeps its list of records.
_RECORDS_KEY = {
    DataFile.NEWS: "items",
    DataFile.DRAWS: "draws",
    DataFile.WATCHES: "pages",
    DataFile.OINP_DRAWS: "draws",
}

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Outcome:
    """What happened to one source in this run."""

    source: SourceConfig
    status: Status
    result: SourceResult = SourceResult()
    error: str | None = None


def run(
    config: Config,
    storage: Storage,
    http: HttpClient,
    *,
    now: dt.datetime,
    run_id: str,
    only: Collection[str] | None = None,
    dry_run: bool = False,
    fetchers: Mapping[SourceType, Fetcher] = FETCHERS,
) -> tuple[SourceStatus, ...]:
    """Fetch every enabled source, merge the results into the stored data, and write it.

    A failing source is recorded in `meta.json`, and its stored data stays as it was (SPEC P4).

    Args:
        config: The source registry.
        storage: Where the data files are read and written.
        http: The shared client for every download.
        now: The time of this run.
        run_id: Identifies the run in meta.json.
        only: IDs of the sources to run. The others are skipped and keep their data.
        dry_run: Validate the output without writing it (SPEC P1).
        fetchers: The `fetch` function for each source type. Tests replace it.

    Returns:
        The status of each source, in config order.

    Raises:
        ValidationError: If a stored file is corrupt or the new output is invalid. Nothing
            is written in that case (SPEC P5).
    """
    stored = {file: storage.load(file) for file in DataFile}
    tagger = Tagger(config.tagging)
    outcomes = [
        _run_source(source, http, now, fetchers, tagger)
        if only is None or source.id in only
        else _skip(source, "it was not selected")
        for source in config.sources
    ]

    bodies = _merge(config, stored, outcomes, now)
    statuses = _statuses(outcomes, stored, bodies, now)

    # Data files keep their old time when nothing in them changed. meta.json always gets
    # the time of this run, because the site shows it as "Last updated".
    documents = {file: build_document(body, stored[file], now) for file, body in bodies.items()}
    meta = {"run_id": run_id, "sources": [status.to_dict() for status in statuses]}
    documents[DataFile.META] = build_document(meta, None, now)
    if dry_run:
        storage.validate_all(documents)
    else:
        storage.write_all(documents)
    return statuses


def _run_source(
    source: SourceConfig,
    http: HttpClient,
    now: dt.datetime,
    fetchers: Mapping[SourceType, Fetcher],
    tagger: Tagger,
) -> _Outcome:
    """Fetch one source inside its own error boundary, and tag any news it returns."""
    if not source.enabled:
        return _skip(source, "it is disabled")
    try:
        result = fetchers[source.type](source, http, now)
        result = dataclasses.replace(result, news=tuple(tagger.tag(i) for i in result.news))
    except TrackerError as err:
        logger.error("%s: failed: %s", source.id, err)
        return _Outcome(source, Status.ERROR, error=str(err))
    # The error boundary of SPEC P4: even a bug in one source must not stop the others.
    # The traceback goes to the log. meta.json is public, so it gets only the error type.
    except Exception as err:
        logger.exception("%s: failed with an unexpected error", source.id)
        return _Outcome(source, Status.ERROR, error=f"Unexpected error ({type(err).__name__})")
    logger.info("%s: ok, %d fetched", source.id, result.count)
    return _Outcome(source, Status.OK, result)


def _skip(source: SourceConfig, reason: str) -> _Outcome:
    """Record a source that doesn't run this time, so its stored data stays as it is."""
    logger.info("%s: skipped because %s", source.id, reason)
    return _Outcome(source, Status.SKIPPED)


def _merge(
    config: Config, stored: StoredFiles, outcomes: Sequence[_Outcome], now: dt.datetime
) -> dict[DataFile, JsonObject]:
    """Combine stored and fetched records into the content of each data file."""
    news = merge_news(
        _records(stored, DataFile.NEWS), [i for o in outcomes for i in o.result.news], now
    )
    draws = merge_draws(
        _records(stored, DataFile.DRAWS), [d for o in outcomes for d in o.result.draws]
    )

    # A page whose source is no longer in the config would otherwise stay on the site forever.
    watched = {source.id for source in config.sources if source.type is SourceType.PAGE_WATCH}
    stored_pages = [page for page in _records(stored, DataFile.WATCHES) if page["id"] in watched]
    pages = merge_pages(stored_pages, [p for o in outcomes for p in o.result.pages])

    bodies: dict[DataFile, JsonObject] = {
        DataFile.NEWS: {"items": news},
        DataFile.WATCHES: {"pages": pages},
    }
    # draws.json names its source, so it can only be written while one is configured.
    draws_url = next((s.url for s in config.sources if s.type is SourceType.EE_DRAWS), None)
    if draws_url is None:
        logger.warning("No ee_draws source is configured, so draws.json is not updated")
    else:
        bodies[DataFile.DRAWS] = {"source_url": draws_url, "draws": draws}

    oinp_draws = _oinp_draws(stored, outcomes)
    if oinp_draws is not None:
        bodies[DataFile.OINP_DRAWS] = {"draws": oinp_draws}
    return bodies


def _oinp_draws(stored: StoredFiles, outcomes: Sequence[_Outcome]) -> list[JsonObject] | None:
    """Return the content of oinp_draws.json, or `None` if no oinp_draws source is configured.

    Each successful run reads the whole history, so it replaces the stored draws. Otherwise
    they stay as they were (SPEC P4).
    """
    outcome = next((o for o in outcomes if o.source.type is SourceType.OINP_DRAWS), None)
    if outcome is None:
        return None
    if outcome.status is Status.OK:
        return sort_oinp_draws(outcome.result.oinp_draws)
    return _records(stored, DataFile.OINP_DRAWS)


def _statuses(
    outcomes: Sequence[_Outcome],
    stored: StoredFiles,
    bodies: Mapping[DataFile, JsonObject],
    now: dt.datetime,
) -> tuple[SourceStatus, ...]:
    """Build each source's entry for meta.json, in config order (SPEC §5.4)."""
    last_successes = _last_successes(stored[DataFile.META])
    new_counts = _new_counts(outcomes, stored, bodies)
    return tuple(
        SourceStatus(
            id=outcome.source.id,
            status=outcome.status,
            items_fetched=outcome.result.count,
            new_items=new_counts[outcome.source.id],
            error=outcome.error,
            # A failed or skipped source keeps the time of its last success.
            last_success_at=(
                now if outcome.status is Status.OK else last_successes.get(outcome.source.id)
            ),
        )
        for outcome in outcomes
    )


def _new_counts(
    outcomes: Sequence[_Outcome], stored: StoredFiles, bodies: Mapping[DataFile, JsonObject]
) -> dict[str, int]:
    """Count, per source, the records this run added to the site (SPEC §5.4).

    News counts only if it survived retention, or old feed entries would count as new on
    every run. A record brought by two sources counts for the first in config order. A
    watched page counts if it changed, and an OINP draw if its ID is new.
    """
    kept_news = {record["id"] for record in bodies[DataFile.NEWS]["items"]}
    known_news = {record["id"] for record in _records(stored, DataFile.NEWS)}
    known_rounds = {record["round"] for record in _records(stored, DataFile.DRAWS)}
    known_oinp = {record["id"] for record in _records(stored, DataFile.OINP_DRAWS)}
    changed_pages = {p["id"] for p in bodies[DataFile.WATCHES]["pages"] if p["changed_in_last_run"]}

    counts = {}
    for outcome in outcomes:
        result = outcome.result
        new_news = {item.id for item in result.news if item.id in kept_news} - known_news
        new_rounds = {draw.round for draw in result.draws} - known_rounds
        known_news |= new_news
        known_rounds |= new_rounds
        changed = sum(page.id in changed_pages for page in result.pages)
        new_oinp = {draw.id for draw in result.oinp_draws} - known_oinp
        counts[outcome.source.id] = len(new_news) + len(new_rounds) + changed + len(new_oinp)
    return counts


def _last_successes(meta: JsonObject | None) -> dict[str, dt.datetime]:
    """Read each source's last success time from the previous meta.json."""
    if meta is None:
        return {}
    return {
        source["id"]: dt.datetime.fromisoformat(source["last_success_at"])
        for source in meta["sources"]
        if source["last_success_at"] is not None
    }


def _records(stored: StoredFiles, file: DataFile) -> list[JsonObject]:
    """Return the records in a stored file, or none if it doesn't exist yet."""
    document = stored[file]
    if document is None:
        return []
    records: list[JsonObject] = document[_RECORDS_KEY[file]]
    return records
