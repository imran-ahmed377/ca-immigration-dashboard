"""Frozen dataclasses for the records the pipeline writes to `site/data/`."""

import datetime as dt
from dataclasses import dataclass
from enum import StrEnum

from tracker.config import Jurisdiction


class Status(StrEnum):
    """Outcome of one source in one run (SPEC §5.4)."""

    OK = "ok"
    ERROR = "error"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class NewsItem:
    """One news entry from a feed (SPEC §5.1)."""

    id: str
    source_id: str
    source_name: str
    jurisdiction: Jurisdiction
    title: str
    url: str
    published_at: dt.datetime
    first_seen_at: dt.datetime
    summary: str | None = None
    tags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Return the JSON form, leaving out `summary` when there is none."""
        record: dict[str, object] = {
            "id": self.id,
            "source_id": self.source_id,
            "source_name": self.source_name,
            "jurisdiction": self.jurisdiction.value,
            "title": self.title,
            "url": self.url,
            "published_at": format_timestamp(self.published_at),
            "first_seen_at": format_timestamp(self.first_seen_at),
            "tags": list(self.tags),
        }
        if self.summary is not None:
            record["summary"] = self.summary
        return record


@dataclass(frozen=True)
class Draw:
    """One Express Entry round of invitations (SPEC §5.2).

    `round` is text because two early rounds have a letter suffix: `91a` and `91b`.
    """

    round: str
    date: dt.date
    category: str
    invitations: int
    crs_cutoff: int

    def to_dict(self) -> dict[str, object]:
        """Return the JSON form."""
        return {
            "round": self.round,
            "date": self.date.isoformat(),
            "category": self.category,
            "invitations": self.invitations,
            "crs_cutoff": self.crs_cutoff,
        }


@dataclass(frozen=True)
class OinpCutoff:
    """The lowest score invited in one OINP stream in one draw (SPEC §5.5).

    `group` names a part of the stream with its own cut-off, such as "TEER 4–5", or is
    `None` when the whole stream shares one.
    """

    stream: str
    score: int
    group: str | None = None

    def to_dict(self) -> dict[str, object]:
        """Return the JSON form, leaving out `group` when there is none."""
        record: dict[str, object] = {"stream": self.stream, "score": self.score}
        if self.group is not None:
            record["group"] = self.group
        return record


@dataclass(frozen=True)
class OinpDraw:
    """One OINP draw, as announced on Ontario's program updates page (SPEC §5.5).

    `invitations` is `None` when the announcement gives no number. `streams` and
    `cutoffs` keep the order in which the announcement mentions them.
    """

    id: str
    date: dt.date
    title: str
    url: str
    invitations: int | None
    streams: tuple[str, ...]
    cutoffs: tuple[OinpCutoff, ...]

    def to_dict(self) -> dict[str, object]:
        """Return the JSON form."""
        return {
            "id": self.id,
            "date": self.date.isoformat(),
            "title": self.title,
            "url": self.url,
            "invitations": self.invitations,
            "streams": list(self.streams),
            "cutoffs": [cutoff.to_dict() for cutoff in self.cutoffs],
        }


@dataclass(frozen=True)
class PageWatch:
    """The latest state of one watched page (SPEC §5.3).

    `last_changed_at` is `None` until the page first differs from its baseline.
    """

    id: str
    name: str
    url: str
    jurisdiction: Jurisdiction
    content_hash: str
    last_checked_at: dt.datetime
    last_changed_at: dt.datetime | None
    changed_in_last_run: bool
    snippet: str

    def to_dict(self) -> dict[str, object]:
        """Return the JSON form."""
        return {
            "id": self.id,
            "name": self.name,
            "url": self.url,
            "jurisdiction": self.jurisdiction.value,
            "content_hash": self.content_hash,
            "last_checked_at": format_timestamp(self.last_checked_at),
            "last_changed_at": _format_optional_timestamp(self.last_changed_at),
            "changed_in_last_run": self.changed_in_last_run,
            "snippet": self.snippet,
        }


@dataclass(frozen=True)
class SourceStatus:
    """How one source did in the latest run (SPEC §5.4).

    `last_success_at` is `None` if the source has never succeeded.
    """

    id: str
    status: Status
    items_fetched: int
    new_items: int
    error: str | None
    last_success_at: dt.datetime | None

    def to_dict(self) -> dict[str, object]:
        """Return the JSON form."""
        return {
            "id": self.id,
            "status": self.status.value,
            "items_fetched": self.items_fetched,
            "new_items": self.new_items,
            "error": self.error,
            "last_success_at": _format_optional_timestamp(self.last_success_at),
        }


def format_timestamp(value: dt.datetime) -> str:
    """Format a time as ISO 8601 UTC with a `Z` suffix, to the second (SPEC §5).

    Raises:
        ValueError: If `value` has no timezone.
    """
    # Python would assume a naive time is in the machine's own timezone, so the same data
    # would produce different output on a laptop and on GitHub.
    if value.tzinfo is None:
        raise ValueError(f"Timestamp {value.isoformat()} has no timezone")
    return value.astimezone(dt.UTC).replace(tzinfo=None).isoformat(timespec="seconds") + "Z"


def _format_optional_timestamp(value: dt.datetime | None) -> str | None:
    """Format a time, or return `None` if there isn't one."""
    return None if value is None else format_timestamp(value)
