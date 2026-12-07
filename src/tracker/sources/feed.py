"""Parse Atom and RSS feeds into news items."""

import datetime as dt
import hashlib
import io
import logging
import time
import warnings
from collections.abc import Mapping
from urllib.parse import urlsplit, urlunsplit

import feedparser
from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning

from tracker.config import SourceConfig, is_web_url
from tracker.errors import ParseError
from tracker.http import HttpClient
from tracker.models import NewsItem

ID_LENGTH = 16
SUMMARY_MAX_LENGTH = 300
ELLIPSIS = "…"

_TRACKING_PARAM_PREFIX = "utm_"
_HTML_TYPES = frozenset({"text/html", "application/xhtml+xml"})
# feedparser converts every date it finds to UTC and names it like this.
_DATE_KEYS = ("published_parsed", "updated_parsed")

logger = logging.getLogger(__name__)


class _SkippedEntryError(Exception):
    """An entry that can't become a news item. The message says why."""


def fetch(source: SourceConfig, http: HttpClient, now: dt.datetime) -> tuple[NewsItem, ...]:
    """Download and parse one feed. `now` becomes each item's `first_seen_at`.

    Raises:
        FetchError: If the download fails.
        ParseError: If the response isn't a usable feed.
    """
    return parse_feed(http.get(source.url), source, now)


def parse_feed(content: bytes, source: SourceConfig, now: dt.datetime) -> tuple[NewsItem, ...]:
    """Turn a feed document into news items, skipping entries that can't be used.

    Raises:
        ParseError: If `content` isn't RSS or Atom, or none of its entries can be used.
    """
    # A stream stops feedparser from treating the content as a URL or file name to open.
    parsed = feedparser.parse(io.BytesIO(content))
    if not parsed.version:
        raise ParseError(f"{source.id}: response is not an RSS or Atom feed")

    items: list[NewsItem] = []
    for entry in parsed.entries:
        try:
            items.append(_parse_entry(entry, source, now))
        except _SkippedEntryError as reason:
            label = _raw_text(entry, "link") or _raw_text(entry, "title")
            logger.warning("%s: skipped entry %r: %s", source.id, label, reason)

    # Losing every entry at once usually means the feed's format changed.
    if parsed.entries and not items:
        raise ParseError(f"{source.id}: none of the {len(parsed.entries)} entries could be used")
    return tuple(items)


def canonical_url(url: str) -> str:
    """Normalize a URL so that trivial variants give the same news ID (SPEC §5.1).

    The scheme and host are lowercased, and the fragment, `utm_*` parameters, and any
    trailing slash are dropped. Other parameters keep their order and encoding.
    """
    parts = urlsplit(url)
    query = "&".join(
        param
        for param in parts.query.split("&")
        if param and not param.lower().startswith(_TRACKING_PARAM_PREFIX)
    )
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, query, ""))


def news_id(url: str) -> str:
    """Return the first 16 hex characters of the SHA-256 of the canonical URL."""
    return hashlib.sha256(canonical_url(url).encode()).hexdigest()[:ID_LENGTH]


def clean_text(text: str, *, is_html: bool) -> str:
    """Remove markup if `is_html`, then collapse all whitespace to single spaces."""
    if is_html:
        # Short text that looks like a URL makes BeautifulSoup warn, but it is still parsed.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", MarkupResemblesLocatorWarning)
            text = BeautifulSoup(text, "html.parser").get_text(" ")
    return " ".join(text.split())


def truncate(text: str, limit: int) -> str:
    """Shorten `text` to at most `limit` characters, cutting at a word boundary.

    Shortened text ends with an ellipsis. A single word longer than the limit is cut.
    """
    if len(text) <= limit:
        return text
    room = limit - len(ELLIPSIS)
    head = text[:room]
    # Step back to the last full word, unless the cut already falls just before a space.
    if text[room] != " " and " " in head:
        head = head.rsplit(" ", 1)[0]
    return head.rstrip(" ,;:") + ELLIPSIS


def _parse_entry(entry: Mapping[str, object], source: SourceConfig, now: dt.datetime) -> NewsItem:
    """Convert one feed entry.

    Raises:
        _SkippedEntryError: If the entry has no usable link, title, or date.
    """
    url = _raw_text(entry, "link")
    if not is_web_url(url):
        raise _SkippedEntryError(f"link {url!r} is not an http(s) URL")
    title = _clean_field(entry, "title")
    if not title:
        raise _SkippedEntryError("no title")
    summary = truncate(_clean_field(entry, "summary"), SUMMARY_MAX_LENGTH)

    return NewsItem(
        id=news_id(url),
        source_id=source.id,
        source_name=source.name,
        jurisdiction=source.jurisdiction,
        title=title,
        url=url,
        published_at=_published_at(entry),
        first_seen_at=now,
        summary=summary or None,
    )


def _published_at(entry: Mapping[str, object]) -> dt.datetime:
    """Return the entry's publication time, falling back to its update time.

    Raises:
        _SkippedEntryError: If the entry has neither (SPEC F1).
    """
    for key in _DATE_KEYS:
        value = entry.get(key)
        if isinstance(value, time.struct_time):
            return dt.datetime(*value[:6], tzinfo=dt.UTC)
    raise _SkippedEntryError("no published or updated date")


def _clean_field(entry: Mapping[str, object], key: str) -> str:
    """Return a text field as plain text, removing markup only if the feed marks it as HTML."""
    detail = entry.get(f"{key}_detail")
    is_html = isinstance(detail, Mapping) and detail.get("type") in _HTML_TYPES
    return clean_text(_raw_text(entry, key), is_html=is_html)


def _raw_text(entry: Mapping[str, object], key: str) -> str:
    """Return a field if it is text, or an empty string. Feed content can't be trusted."""
    value = entry.get(key)
    return value if isinstance(value, str) else ""
