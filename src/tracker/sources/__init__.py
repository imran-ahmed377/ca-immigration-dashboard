"""Source types, one module each, that turn external content into models."""

from collections.abc import Mapping

from tracker.config import SourceType
from tracker.sources import ee_draws, feed, page_watch
from tracker.sources.base import Fetcher

# A new source type needs its own module and one entry here.
FETCHERS: Mapping[SourceType, Fetcher] = {
    SourceType.FEED: feed.fetch,
    SourceType.EE_DRAWS: ee_draws.fetch,
    SourceType.PAGE_WATCH: page_watch.fetch,
}
