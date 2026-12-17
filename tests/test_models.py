"""Tests that models serialize to the shapes in SPEC §5 and match the JSON Schemas."""

import datetime as dt
import json
from dataclasses import replace
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from tracker.config import Jurisdiction
from tracker.models import (
    Draw,
    NewsItem,
    OinpCutoff,
    OinpDraw,
    PageWatch,
    SourceStatus,
    Status,
    format_timestamp,
)

SCHEMAS_DIR = Path(__file__).parents[1] / "schemas"
SCHEMA_NAMES = ["draws", "meta", "news", "oinp_draws", "watches"]

NOON = dt.datetime(2026, 10, 16, 12, 0, tzinfo=dt.UTC)
NOON_TEXT = "2026-10-16T12:00:00Z"

NEWS_ITEM = NewsItem(
    id="3f9a1c2b7d4e5f60",
    source_id="ircc_news",
    source_name="IRCC news releases",
    jurisdiction=Jurisdiction.FEDERAL,
    title="A title",
    url="https://example.com/news",
    published_at=NOON,
    first_seen_at=NOON,
    summary="A summary.",
    tags=("express-entry", "pnp"),
)
DRAW = Draw(
    round="450",
    date=dt.date(2026, 10, 16),
    category="French-language proficiency",
    invitations=5000,
    crs_cutoff=435,
)
OINP_DRAW = OinpDraw(
    id="2026-12-01-general-draw",
    date=dt.date(2026, 12, 1),
    title="Ontario Workforce Priority Stream: General draw",
    url="https://example.com/oinp#dec1-2",
    invitations=1798,
    streams=("workforce-priority",),
    cutoffs=(
        OinpCutoff("workforce-priority", 97, "TEER 0–3"),
        OinpCutoff("workforce-priority", 83),
    ),
)
PAGE_WATCH = PageWatch(
    id="oinp_updates",
    name="OINP program updates",
    url="https://example.com/oinp",
    jurisdiction=Jurisdiction.ONTARIO,
    content_hash="a" * 64,
    last_checked_at=NOON,
    last_changed_at=NOON,
    changed_in_last_run=True,
    snippet="Some text",
)
SOURCE_STATUS = SourceStatus(
    id="ee_draws",
    status=Status.OK,
    items_fetched=62,
    new_items=1,
    error=None,
    last_success_at=NOON,
)


def _validator(name: str) -> Draft202012Validator:
    """Load the schema for `site/data/<name>.json`."""
    schema = json.loads((SCHEMAS_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(schema)


type Record = NewsItem | Draw | OinpDraw | PageWatch | SourceStatus


def _document(record: Record) -> tuple[str, dict[str, object]]:
    """Wrap a record in the rest of its file, and return the file's name and content."""
    data = record.to_dict()
    match record:
        case NewsItem():
            name, body = "news", {"items": [data]}
        case Draw():
            name, body = "draws", {"draws": [data], "source_url": "https://example.com/draws"}
        case OinpDraw():
            name, body = "oinp_draws", {"draws": [data]}
        case PageWatch():
            name, body = "watches", {"pages": [data]}
        case SourceStatus():
            name, body = "meta", {"sources": [data], "run_id": "local"}
    return name, {"generated_at": NOON_TEXT, **body}


def test_news_item_to_dict_matches_spec_shape() -> None:
    """Every field in SPEC §5.1 is present under its documented name."""
    assert NEWS_ITEM.to_dict() == {
        "id": "3f9a1c2b7d4e5f60",
        "source_id": "ircc_news",
        "source_name": "IRCC news releases",
        "jurisdiction": "federal",
        "title": "A title",
        "url": "https://example.com/news",
        "published_at": NOON_TEXT,
        "first_seen_at": NOON_TEXT,
        "summary": "A summary.",
        "tags": ["express-entry", "pnp"],
    }


def test_news_item_without_summary_omits_the_field() -> None:
    """A missing summary is left out, not written as null."""
    assert "summary" not in replace(NEWS_ITEM, summary=None).to_dict()


def test_draw_to_dict_matches_spec_shape() -> None:
    """Every field in SPEC §5.2 is present, with a plain date."""
    assert DRAW.to_dict() == {
        "round": "450",
        "date": "2026-10-16",
        "category": "French-language proficiency",
        "invitations": 5000,
        "crs_cutoff": 435,
    }


def test_oinp_draw_to_dict_matches_spec_shape() -> None:
    """Every field in SPEC §5.5 is present, and a cut-off without a group has no `group`."""
    assert OINP_DRAW.to_dict() == {
        "id": "2026-12-01-general-draw",
        "date": "2026-12-01",
        "title": "Ontario Workforce Priority Stream: General draw",
        "url": "https://example.com/oinp#dec1-2",
        "invitations": 1798,
        "streams": ["workforce-priority"],
        "cutoffs": [
            {"stream": "workforce-priority", "score": 97, "group": "TEER 0–3"},
            {"stream": "workforce-priority", "score": 83},
        ],
    }


def test_page_watch_to_dict_matches_spec_shape() -> None:
    """Every field in SPEC §5.3 is present under its documented name."""
    assert PAGE_WATCH.to_dict() == {
        "id": "oinp_updates",
        "name": "OINP program updates",
        "url": "https://example.com/oinp",
        "jurisdiction": "ontario",
        "content_hash": "a" * 64,
        "last_checked_at": NOON_TEXT,
        "last_changed_at": NOON_TEXT,
        "changed_in_last_run": True,
        "snippet": "Some text",
    }


def test_source_status_to_dict_matches_spec_shape() -> None:
    """Every field in SPEC §5.4 is present, with null for no error."""
    assert SOURCE_STATUS.to_dict() == {
        "id": "ee_draws",
        "status": "ok",
        "items_fetched": 62,
        "new_items": 1,
        "error": None,
        "last_success_at": NOON_TEXT,
    }


@pytest.mark.parametrize("name", SCHEMA_NAMES)
def test_schema_file_is_itself_valid(name: str) -> None:
    """Each schema follows the JSON Schema standard, so its rules can be applied."""
    Draft202012Validator.check_schema(_validator(name).schema)


@pytest.mark.parametrize(
    "record",
    [
        pytest.param(NEWS_ITEM, id="news"),
        pytest.param(replace(NEWS_ITEM, summary=None, tags=()), id="news-minimal"),
        pytest.param(DRAW, id="draw"),
        pytest.param(OINP_DRAW, id="oinp-draw"),
        pytest.param(replace(OINP_DRAW, invitations=None, cutoffs=()), id="oinp-draw-minimal"),
        pytest.param(PAGE_WATCH, id="page"),
        pytest.param(replace(PAGE_WATCH, last_changed_at=None), id="page-baseline"),
        pytest.param(SOURCE_STATUS, id="status"),
        pytest.param(
            replace(SOURCE_STATUS, status=Status.ERROR, error="HTTP 503", last_success_at=None),
            id="status-never-succeeded",
        ),
        # These fail if someone adds an enum member without updating the schemas.
        *(pytest.param(replace(NEWS_ITEM, jurisdiction=j), id=f"news-{j}") for j in Jurisdiction),
        *(pytest.param(replace(PAGE_WATCH, jurisdiction=j), id=f"page-{j}") for j in Jurisdiction),
        *(pytest.param(replace(SOURCE_STATUS, status=s), id=f"status-{s}") for s in Status),
    ],
)
def test_to_dict_output_validates_against_schema(
    record: Record,
) -> None:
    """Whatever a model can produce, its schema accepts."""
    name, document = _document(record)

    assert [error.message for error in _validator(name).iter_errors(document)] == []


@pytest.mark.parametrize(
    "record",
    [
        pytest.param(replace(NEWS_ITEM, url="javascript:alert(1)"), id="unsafe-url"),
        pytest.param(replace(NEWS_ITEM, summary="x" * 301), id="summary-too-long"),
        pytest.param(replace(NEWS_ITEM, id="not-a-hash"), id="malformed-news-id"),
        pytest.param(replace(NEWS_ITEM, title=""), id="empty-title"),
        pytest.param(replace(DRAW, invitations="5,000"), id="number-as-text"),
        pytest.param(replace(DRAW, round=450), id="round-as-number"),
        pytest.param(replace(DRAW, round="91A"), id="round-capital-suffix"),
        pytest.param(replace(DRAW, crs_cutoff=-1), id="negative-number"),
        pytest.param(replace(OINP_DRAW, invitations=0), id="oinp-no-invitations"),
        pytest.param(replace(OINP_DRAW, streams=()), id="oinp-no-stream"),
        pytest.param(replace(OINP_DRAW, streams=("Foreign Worker",)), id="oinp-stream-not-an-id"),
        pytest.param(replace(OINP_DRAW, id="general-draw"), id="oinp-id-without-date"),
        pytest.param(replace(OINP_DRAW, url="javascript:alert(1)"), id="oinp-unsafe-url"),
        pytest.param(
            replace(OINP_DRAW, cutoffs=(OinpCutoff("workforce-priority", 1201),)),
            id="oinp-score-too-high",
        ),
        pytest.param(
            replace(OINP_DRAW, cutoffs=(OinpCutoff("workforce-priority", 90, ""),)),
            id="oinp-empty-group",
        ),
        pytest.param(replace(PAGE_WATCH, content_hash="abc"), id="malformed-hash"),
        pytest.param(replace(PAGE_WATCH, snippet="x" * 281), id="snippet-too-long"),
    ],
)
def test_schema_bad_value_is_rejected(
    record: Record,
) -> None:
    """Values that break SPEC §5 don't validate, even though Python allows them."""
    name, document = _document(record)

    assert not _validator(name).is_valid(document)


@pytest.mark.parametrize("record", [NEWS_ITEM, DRAW, OINP_DRAW, PAGE_WATCH, SOURCE_STATUS])
def test_schema_unknown_top_level_field_is_rejected(
    record: Record,
) -> None:
    """Files can't grow undocumented fields."""
    name, document = _document(record)

    assert not _validator(name).is_valid(document | {"extra": 1})


def test_format_timestamp_other_timezone_converts_to_utc() -> None:
    """A Toronto time is written as the same moment in UTC, without fractions of a second."""
    toronto = dt.timezone(dt.timedelta(hours=-4))

    text = format_timestamp(dt.datetime(2026, 10, 16, 8, 0, 0, 999, tzinfo=toronto))

    assert text == NOON_TEXT


def test_format_timestamp_naive_time_raises_value_error() -> None:
    """A time without a timezone is a bug, so it isn't guessed."""
    with pytest.raises(ValueError, match="no timezone"):
        format_timestamp(dt.datetime(2026, 10, 16, 12, 0))
