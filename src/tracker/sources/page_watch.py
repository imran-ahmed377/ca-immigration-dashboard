"""Extract and hash the text of a watched page so that changes can be detected."""

import datetime as dt
import hashlib

from bs4 import BeautifulSoup

from tracker.config import SourceConfig
from tracker.errors import ParseError
from tracker.http import HttpClient
from tracker.models import PageWatch
from tracker.sources.base import SourceResult
from tracker.text import collapse_whitespace, truncate

SNIPPET_MAX_LENGTH = 280


def fetch(source: SourceConfig, http: HttpClient, now: dt.datetime) -> SourceResult:
    """Download one watched page and record its state at `now`.

    Raises:
        FetchError: If the download fails.
        ParseError: If the page has no usable text where the selector points.
    """
    return SourceResult(pages=(parse_page(http.get(source.url), source, now),))


def parse_page(content: bytes, source: SourceConfig, now: dt.datetime) -> PageWatch:
    """Hash the text that `source.selector` picks out, after removing `ignore_selectors`.

    Whether the page changed is decided later, by comparing with stored data in
    `storage.merge_pages`, so the result always looks like an unchanged baseline.

    Raises:
        ParseError: If nothing matches the selector, or what matches has no text.
    """
    text = extract_text(content, source)
    return PageWatch(
        id=source.id,
        name=source.name,
        url=source.url,
        jurisdiction=source.jurisdiction,
        content_hash=hashlib.sha256(text.encode()).hexdigest(),
        last_checked_at=now,
        last_changed_at=None,
        changed_in_last_run=False,
        snippet=truncate(text, SNIPPET_MAX_LENGTH),
    )


def extract_text(content: bytes, source: SourceConfig) -> str:
    """Return the normalized text that gets hashed (SPEC F3).

    BeautifulSoup leaves out the contents of `<script>` and `<style>`, and comments.

    Raises:
        ParseError: If nothing matches the selector, or what matches has no text.
    """
    soup = BeautifulSoup(content, "html.parser")

    # Removing from the whole page lets an ignore selector use context outside the match.
    for selector in source.ignore_selectors:
        for element in soup.select(selector):
            element.decompose()

    # Every match counts, in page order, so a change in any of them is noticed.
    matches = soup.select(source.selector)
    if not matches:
        raise ParseError(f"{source.id}: no element matches selector {source.selector!r}")
    text = collapse_whitespace(" ".join(match.get_text(" ") for match in matches))

    # An empty page would hash the same on every run, hiding a broken page as "unchanged".
    if not text:
        raise ParseError(f"{source.id}: selector {source.selector!r} matches no text")
    return text
