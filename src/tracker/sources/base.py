"""The `Fetcher` protocol and `SourceResult` type that every source module shares."""

import datetime as dt
from dataclasses import dataclass
from typing import Protocol

from tracker.config import SourceConfig
from tracker.http import HttpClient
from tracker.models import Draw, NewsItem, OinpDraw, PageWatch


@dataclass(frozen=True)
class SourceResult:
    """The records one source produced in one run. Each source type fills one field."""

    news: tuple[NewsItem, ...] = ()
    draws: tuple[Draw, ...] = ()
    pages: tuple[PageWatch, ...] = ()
    oinp_draws: tuple[OinpDraw, ...] = ()

    @property
    def count(self) -> int:
        """Return how many records there are, of any kind."""
        return len(self.news) + len(self.draws) + len(self.pages) + len(self.oinp_draws)


class Fetcher(Protocol):
    """A source module's `fetch` function."""

    def __call__(self, source: SourceConfig, http: HttpClient, now: dt.datetime) -> SourceResult:
        """Download and parse `source`, treating `now` as the time of this run.

        Raises:
            TrackerError: If the source can't be fetched or parsed.
        """
        ...
