"""Tests for loading, merging, validating, and writing the data files."""

import datetime as dt
from pathlib import Path
from typing import Any

import pytest

from tracker.config import Jurisdiction
from tracker.errors import ValidationError
from tracker.models import Draw, NewsItem, OinpDraw, PageWatch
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

SCHEMAS_DIR = Path(__file__).parents[1] / "schemas"
NOW = dt.datetime(2026, 10, 19, 22, 0, tzinfo=dt.UTC)
NOW_TEXT = "2026-10-19T22:00:00Z"
LATER = NOW + dt.timedelta(hours=4)
LATER_TEXT = "2026-10-20T02:00:00Z"


# Any: the changes are whatever fields a test overrides, each with its own type.
def _news(number: int = 1, **changes: Any) -> NewsItem:  # noqa: ANN401
    """Build a valid news item whose ID comes from `number`."""
    fields: dict[str, Any] = {
        "id": f"{number:016x}",
        "source_id": "news",
        "source_name": "News",
        "jurisdiction": Jurisdiction.FEDERAL,
        "title": "Résumé of changes",
        "url": f"https://example.com/{number}",
        "published_at": NOW,
        "first_seen_at": NOW,
    }
    return NewsItem(**(fields | changes))


def _draw(number: str, crs_cutoff: int = 435) -> Draw:
    """Build a valid draw."""
    return Draw(number, dt.date(2026, 10, 16), "French", 5000, crs_cutoff)


def _page(page_id: str = "page", content: str = "a", checked_at: dt.datetime = NOW) -> PageWatch:
    """Build a page as a source would return it, before any comparison with stored data."""
    return PageWatch(
        id=page_id,
        name="Page",
        url="https://example.com/page",
        jurisdiction=Jurisdiction.ONTARIO,
        content_hash=content * 64,
        last_checked_at=checked_at,
        last_changed_at=None,
        changed_in_last_run=False,
        snippet="Text",
    )


def _news_document(*items: NewsItem) -> JsonObject:
    """Build a valid news.json."""
    return {"generated_at": NOW_TEXT, "items": [item.to_dict() for item in items]}


def _ids(records: list[JsonObject]) -> list[int]:
    """Return the numbers that `_news` built the IDs from."""
    return [int(record["id"], base=16) for record in records]


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    """Provide a data folder that doesn't exist yet."""
    return tmp_path / "data"


@pytest.fixture
def storage(data_dir: Path) -> Storage:
    """Provide storage that uses the real schemas and a temporary data folder."""
    return Storage(data_dir, SCHEMAS_DIR)


# Loading


def test_load_missing_file_returns_none(storage: Storage) -> None:
    """The first run has no stored data, and that isn't an error."""
    assert storage.load(DataFile.NEWS) is None


def test_load_written_file_returns_same_document(storage: Storage) -> None:
    """What one run writes, the next run reads back."""
    document = _news_document(_news())
    storage.write_all({DataFile.NEWS: document})

    assert storage.load(DataFile.NEWS) == document


@pytest.mark.parametrize(
    ("content", "message"),
    [
        pytest.param(b"", "news.json is not valid JSON", id="empty"),
        pytest.param(b'{"items": [', "news.json is not valid JSON", id="truncated"),
        pytest.param(b"\xff\xfe", "news.json is not valid JSON", id="not-utf-8"),
        pytest.param(b'{"items": []}', "news.json is invalid", id="wrong-shape"),
    ],
)
def test_load_corrupt_file_raises_validation_error(
    storage: Storage, data_dir: Path, content: bytes, message: str
) -> None:
    """Stored history is never silently replaced by an empty start."""
    data_dir.mkdir()
    (data_dir / "news.json").write_bytes(content)

    with pytest.raises(ValidationError, match=message):
        storage.load(DataFile.NEWS)


# Writing


def test_write_all_document_has_deterministic_format(storage: Storage, data_dir: Path) -> None:
    """UTF-8 text, sorted keys, 2-space indent, and a trailing newline (SPEC P6)."""
    storage.write_all(
        {DataFile.META: {"sources": [], "run_id": "é", "generated_at": NOW_TEXT}},
    )

    assert (data_dir / "meta.json").read_bytes() == (
        '{\n  "generated_at": "2026-10-19T22:00:00Z",\n  "run_id": "é",\n  "sources": []\n}\n'
    ).encode()


def test_write_all_invalid_document_leaves_every_file_untouched(
    storage: Storage, data_dir: Path
) -> None:
    """One invalid file stops all writes, so the files never come from different runs."""
    storage.write_all({DataFile.NEWS: _news_document(_news(1))})
    before = (data_dir / "news.json").read_bytes()

    with pytest.raises(ValidationError, match=r"draws\.json is invalid"):
        storage.write_all(
            {DataFile.NEWS: _news_document(_news(2)), DataFile.DRAWS: {"draws": "none"}}
        )

    assert (data_dir / "news.json").read_bytes() == before
    assert [path.name for path in data_dir.iterdir()] == ["news.json"]


def test_validate_all_invalid_document_raises_without_writing(
    storage: Storage, data_dir: Path
) -> None:
    """Checking alone never creates or changes files."""
    with pytest.raises(ValidationError, match=r"draws\.json is invalid"):
        storage.validate_all(
            {DataFile.NEWS: _news_document(_news()), DataFile.DRAWS: {"draws": "none"}}
        )

    assert not data_dir.exists()


def test_write_all_interrupted_write_keeps_old_file(
    storage: Storage, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the final rename fails, the old file survives and no temporary file is left."""
    storage.write_all({DataFile.NEWS: _news_document(_news(1))})
    before = (data_dir / "news.json").read_bytes()

    def fail(_path: Path, _target: Path) -> None:
        """Mimic a disk error at the moment of the rename."""
        raise OSError("disk error")

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError, match="disk error"):
        storage.write_all({DataFile.NEWS: _news_document(_news(2))})

    assert (data_dir / "news.json").read_bytes() == before
    assert [path.name for path in data_dir.iterdir()] == ["news.json"]


def test_update_same_input_later_gives_identical_bytes(storage: Storage, data_dir: Path) -> None:
    """Repeating a run with nothing new produces no git diff, even hours later."""
    contents = []
    for now in (NOW, LATER):
        previous = storage.load(DataFile.NEWS)
        stored = previous["items"] if previous else []
        fetched = [_news(2, tags=("pnp",), first_seen_at=now), _news(1, first_seen_at=now)]
        body = {"items": merge_news(stored, fetched, now)}
        storage.write_all({DataFile.NEWS: build_document(body, previous, now)})
        contents.append((data_dir / "news.json").read_bytes())

    assert contents[0] == contents[1]


# Generated time


def test_build_document_unchanged_body_keeps_previous_time() -> None:
    """`generated_at` says when the content last changed, not when it was last checked."""
    previous = {"generated_at": NOW_TEXT, "items": []}

    assert build_document({"items": []}, previous, LATER) == previous


@pytest.mark.parametrize(
    "previous",
    [
        pytest.param({"generated_at": NOW_TEXT, "items": []}, id="changed-body"),
        pytest.param(None, id="no-previous"),
    ],
)
def test_build_document_new_content_uses_current_time(previous: JsonObject | None) -> None:
    """A changed or brand-new file gets the time of this run."""
    body = {"items": [_news().to_dict()]}

    assert build_document(body, previous, LATER)["generated_at"] == LATER_TEXT


# News


def test_merge_news_new_items_join_stored_items() -> None:
    """Items that left the feed stay in the data."""
    merged = merge_news([_news(1).to_dict()], [_news(2)], NOW)

    assert _ids(merged) == [1, 2]


def test_merge_news_duplicate_keeps_first_record_and_adds_tags() -> None:
    """The first-seen record wins, and only missing tags are added to it (SPEC P2)."""
    first = _news(tags=("pnp", "fees"))
    second = _news(title="Edited", source_id="other", first_seen_at=LATER, tags=("fees", "oinp"))

    merged = merge_news([first.to_dict()], [second], LATER)

    assert merged == [first.to_dict() | {"tags": ["pnp", "fees", "oinp"]}]


def test_merge_news_duplicate_within_one_run_is_merged() -> None:
    """Two feeds carrying the same release produce one item."""
    merged = merge_news([], [_news(tags=("pnp",)), _news(tags=("fees",))], NOW)

    assert [record["tags"] for record in merged] == [["pnp", "fees"]]


def test_merge_news_items_are_sorted_newest_first_then_by_id() -> None:
    """The order never depends on the order of arrival (SPEC §5.1)."""
    older = NOW - dt.timedelta(days=1)

    merged = merge_news([], [_news(3), _news(1, published_at=older), _news(2)], NOW)

    assert _ids(merged) == [2, 3, 1]


def test_merge_news_items_older_than_365_days_are_dropped() -> None:
    """An item exactly 365 days old stays, and one a second older goes (SPEC P3)."""
    limit = NOW - dt.timedelta(days=365)
    too_old = limit - dt.timedelta(seconds=1)

    merged = merge_news(
        [_news(1, published_at=limit).to_dict(), _news(2, published_at=too_old).to_dict()], [], NOW
    )

    assert _ids(merged) == [1]


def test_merge_news_over_1000_items_drops_the_oldest() -> None:
    """The cap removes from the old end of the list (SPEC P3)."""
    items = [_news(n, published_at=NOW - dt.timedelta(minutes=n)) for n in range(1002)]

    merged = merge_news([], items, NOW)

    assert _ids(merged) == list(range(1000))


# Draws


def test_merge_draws_same_round_uses_fetched_values() -> None:
    """IRCC's corrections replace stored values, and other rounds are kept (SPEC P2)."""
    stored = [_draw("449").to_dict(), _draw("450", crs_cutoff=400).to_dict()]

    merged = merge_draws(stored, [_draw("450", crs_cutoff=435), _draw("451")])

    assert [(record["round"], record["crs_cutoff"]) for record in merged] == [
        ("451", 435),
        ("450", 435),
        ("449", 435),
    ]


def test_merge_draws_rounds_sort_by_number_then_suffix() -> None:
    """Text rounds sort as numbers, and lettered rounds keep their place (SPEC §5.2)."""
    rounds = ["9", "91a", "100", "92", "91b", "90"]

    merged = merge_draws([], [_draw(number) for number in rounds])

    assert [record["round"] for record in merged] == ["100", "92", "91b", "91a", "90", "9"]


# OINP draws


def _oinp_draw(draw_id: str, date: dt.date) -> OinpDraw:
    """Build an OINP draw with the given ID and date."""
    return OinpDraw(
        draw_id, date, "Title", "https://example.com/oinp", 100, ("foreign-worker",), ()
    )


def test_sort_oinp_draws_newest_first_then_by_id() -> None:
    """Draws are ordered by date, newest first, and by ID within a day (SPEC §5.5)."""
    may, june = dt.date(2026, 5, 4), dt.date(2026, 6, 1)
    draws = [_oinp_draw("may-b", may), _oinp_draw("june", june), _oinp_draw("may-a", may)]

    records = sort_oinp_draws(draws)

    assert [record["id"] for record in records] == ["june", "may-a", "may-b"]


# Watched pages


def test_merge_pages_first_sight_is_a_baseline() -> None:
    """The first run records the page without calling it a change (SPEC F3)."""
    [page] = merge_pages([], [_page()])

    assert page["changed_in_last_run"] is False
    assert page["last_changed_at"] is None


def test_merge_pages_different_hash_is_a_change() -> None:
    """A new hash marks the page as changed at the time of this check."""
    stored = merge_pages([], [_page(content="a")])

    [page] = merge_pages(stored, [_page(content="b", checked_at=LATER)])

    assert page["changed_in_last_run"] is True
    assert page["last_changed_at"] == LATER_TEXT
    assert page["content_hash"] == "b" * 64


def test_merge_pages_same_hash_keeps_last_change_time() -> None:
    """A quiet run clears the changed flag but remembers when the last change was."""
    baseline = merge_pages([], [_page(content="a")])
    changed = merge_pages(baseline, [_page(content="b")])

    [page] = merge_pages(changed, [_page(content="b", checked_at=LATER)])

    assert page["changed_in_last_run"] is False
    assert page["last_changed_at"] == NOW_TEXT
    assert page["last_checked_at"] == LATER_TEXT


def test_merge_pages_page_not_fetched_keeps_stored_record() -> None:
    """A failed or skipped page keeps its data, and pages are ordered by ID (SPEC P4)."""
    stored = merge_pages([], [_page("b")])

    merged = merge_pages(stored, [_page("c"), _page("a")])

    assert [page["id"] for page in merged] == ["a", "b", "c"]
    assert merged[1] == stored[0]
