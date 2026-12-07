"""Tests for the feed source, using saved real feeds and small handwritten ones."""

import datetime as dt
import hashlib
import logging
from pathlib import Path

import pytest

from tracker.config import Jurisdiction, SourceConfig, SourceType
from tracker.errors import ParseError
from tracker.models import NewsItem
from tracker.sources.feed import canonical_url, fetch, news_id, parse_feed, truncate
from tracker.storage import DataFile, Storage

FIXTURES = Path(__file__).parent / "fixtures"
SCHEMAS_DIR = Path(__file__).parents[1] / "schemas"
NOW = dt.datetime(2026, 12, 7, 12, 0, tzinfo=dt.UTC)
SOURCE = SourceConfig(
    id="ircc_news",
    name="IRCC news releases",
    type=SourceType.FEED,
    jurisdiction=Jurisdiction.FEDERAL,
    url="https://example.com/feed",
    enabled=True,
)
FIRST_FIXTURE_URL = (
    "https://www.canada.ca/en/immigration-refugees-citizenship/news/2026/11/"
    "building-a-stronger-canada-through-a-well-managed-predictable-immigration-system.html"
)


def _entry(
    *,
    title: str = "Title",
    link: str | None = "https://example.com/a",
    updated: str | None = "2026-11-05T16:30:00-05:00",
    published: str | None = None,
    summary: str | None = None,
    title_type: str = "text",
) -> str:
    """Build one Atom entry. Pass `None` to leave an element out."""
    parts = [f'<title type="{title_type}">{title}</title>', "<id>urn:uuid:1</id>"]
    if link is not None:
        parts.append(f'<link href="{link}"/>')
    if updated is not None:
        parts.append(f"<updated>{updated}</updated>")
    if published is not None:
        parts.append(f"<published>{published}</published>")
    if summary is not None:
        parts.append(f'<summary type="html">{summary}</summary>')
    return f"<entry>{''.join(parts)}</entry>"


def _atom(*entries: str) -> bytes:
    """Wrap entries in a minimal Atom feed."""
    return (
        '<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom">'
        f"<title>Feed</title><id>urn:feed</id><updated>2026-12-07T00:00:00Z</updated>"
        f"{''.join(entries)}</feed>"
    ).encode()


def _parse_one(entry: str) -> NewsItem:
    """Parse a feed holding one entry and return its only item."""
    [item] = parse_feed(_atom(entry), SOURCE, NOW)
    return item


class FakeHttp:
    """Stand-in for `HttpClient` that returns fixed content and records requested URLs."""

    def __init__(self, content: bytes) -> None:
        """Serve `content` for every request."""
        self.content = content
        self.urls: list[str] = []

    def get(self, url: str) -> bytes:
        """Record the URL and return the content."""
        self.urls.append(url)
        return self.content


# Real feeds


def test_parse_feed_ircc_fixture_maps_first_entry() -> None:
    """The first saved IRCC entry becomes a complete news item in UTC."""
    items = parse_feed((FIXTURES / "ircc_news.xml").read_bytes(), SOURCE, NOW)

    first = items[0]
    assert len(items) == 50
    assert first.title == (
        "Building a stronger Canada through a well-managed, predictable immigration system"
    )
    assert first.url == FIRST_FIXTURE_URL
    assert first.id == hashlib.sha256(FIRST_FIXTURE_URL.encode()).hexdigest()[:16]
    assert first.published_at == dt.datetime(2026, 11, 5, 21, 30, tzinfo=dt.UTC)
    assert first.first_seen_at == NOW
    assert (first.source_id, first.source_name, first.jurisdiction) == (
        "ircc_news",
        "IRCC news releases",
        Jurisdiction.FEDERAL,
    )
    assert first.summary is not None
    assert first.summary.startswith("An immigration system that is well-managed")
    assert first.tags == ()


@pytest.mark.parametrize(
    ("fixture", "count"), [("ircc_news.xml", 50), ("gc_immigration_topic.xml", 100)]
)
def test_parse_feed_fixture_output_validates_against_schema(
    tmp_path: Path, fixture: str, count: int
) -> None:
    """Every entry in the real feeds survives, and the result is valid news.json content."""
    items = parse_feed((FIXTURES / fixture).read_bytes(), SOURCE, NOW)
    document = {"generated_at": "2026-12-07T12:00:00Z", "items": [i.to_dict() for i in items]}

    Storage(tmp_path, SCHEMAS_DIR).validate(DataFile.NEWS, document)
    assert len(items) == count


def test_fetch_downloads_configured_url_and_parses_it() -> None:
    """`fetch` asks the shared client for the source's URL."""
    http = FakeHttp(_atom(_entry()))

    items = fetch(SOURCE, http, NOW)  # type: ignore[arg-type]

    assert http.urls == ["https://example.com/feed"]
    assert len(items) == 1


# Canonical URL and ID


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        pytest.param(
            "HTTPS://WWW.Canada.CA/en/News.html", "https://www.canada.ca/en/News.html", id="case"
        ),
        pytest.param("https://example.com/a/", "https://example.com/a", id="trailing-slash"),
        pytest.param("https://example.com/a#top", "https://example.com/a", id="fragment"),
        pytest.param(
            "https://example.com/a?utm_source=x&id=7&UTM_medium=y",
            "https://example.com/a?id=7",
            id="tracking-params",
        ),
        pytest.param(
            "https://example.com/a/?utm_source=x#top", "https://example.com/a", id="all-at-once"
        ),
        pytest.param(
            "https://example.com/a?b=2&a=%20", "https://example.com/a?b=2&a=%20", id="kept-as-is"
        ),
    ],
)
def test_canonical_url_variant_is_normalized(url: str, expected: str) -> None:
    """Each rule in SPEC §5.1 applies, and nothing else changes."""
    assert canonical_url(url) == expected


def test_news_id_url_variants_share_one_id() -> None:
    """The same release linked in different ways is deduplicated."""
    ids = {news_id(url) for url in ("https://Example.com/a/", "https://example.com/a#x")}

    assert ids == {hashlib.sha256(b"https://example.com/a").hexdigest()[:16]}


# Summary and title cleanup


def test_parse_feed_summary_html_becomes_plain_text() -> None:
    """Tags go, entities are decoded, and whitespace collapses."""
    summary = (
        "&lt;p&gt;New  rules&amp;nbsp;for &lt;b&gt;PGWP&lt;/b&gt; &amp;amp; permits.&lt;/p&gt;"
    )

    item = _parse_one(_entry(summary=summary))

    assert item.summary == "New rules for PGWP & permits."


@pytest.mark.parametrize("summary", [None, "", "&lt;p&gt; &lt;/p&gt;"])
def test_parse_feed_missing_or_blank_summary_is_none(summary: str | None) -> None:
    """No summary is stored rather than an empty one (SPEC §5.1)."""
    assert _parse_one(_entry(summary=summary)).summary is None


def test_parse_feed_long_summary_is_truncated_on_a_word() -> None:
    """A long summary keeps only whole words, ends with an ellipsis, and fits 300 characters."""
    item = _parse_one(_entry(summary="word " * 100))

    assert item.summary is not None
    assert len(item.summary) <= 300
    assert item.summary.endswith("word…")
    assert set(item.summary.removesuffix("…").split(" ")) == {"word"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("one two", "one two", id="short-unchanged"),
        pytest.param("one two three", "one two three", id="exactly-at-limit"),
        pytest.param("one two three four", "one two…", id="cut-mid-word"),
        pytest.param("one two, three four", "one two…", id="trailing-comma"),
        pytest.param("abc defghijk lmnop", "abc defghijk…", id="cut-at-word-end"),
        pytest.param("onetwothreefour", "onetwothreef…", id="one-long-word"),
    ],
)
def test_truncate_text_fits_limit_of_13(text: str, expected: str) -> None:
    """Word-boundary rules, checked against a small limit."""
    assert truncate(text, 13) == expected


def test_parse_feed_plain_text_title_keeps_angle_brackets() -> None:
    """A title marked as text is never treated as markup."""
    item = _parse_one(_entry(title="Rules for &lt;script&gt; tags"))

    assert item.title == "Rules for <script> tags"


def test_parse_feed_html_title_loses_markup() -> None:
    """A title marked as HTML is reduced to its text."""
    item = _parse_one(_entry(title="&lt;b&gt;Bold&lt;/b&gt; news", title_type="html"))

    assert item.title == "Bold news"


# Dates


def test_parse_feed_published_date_wins_over_updated() -> None:
    """When both exist, the publication date is used."""
    item = _parse_one(_entry(published="2026-11-01T09:00:00Z", updated="2026-11-03T09:00:00Z"))

    assert item.published_at == dt.datetime(2026, 11, 1, 9, 0, tzinfo=dt.UTC)


def test_parse_feed_missing_published_date_uses_updated() -> None:
    """Government of Canada feeds only have `updated`, converted here to UTC."""
    item = _parse_one(_entry(published=None, updated="2026-11-05T16:30:00-05:00"))

    assert item.published_at == dt.datetime(2026, 11, 5, 21, 30, tzinfo=dt.UTC)


def test_parse_feed_rss_pub_date_is_used() -> None:
    """RSS 2.0 feeds work too."""
    rss = (
        b'<?xml version="1.0"?><rss version="2.0"><channel><title>F</title><item>'
        b"<title>RSS item</title><link>https://example.com/rss</link>"
        b"<pubDate>Thu, 05 Nov 2026 16:30:00 -0500</pubDate></item></channel></rss>"
    )

    [item] = parse_feed(rss, SOURCE, NOW)

    assert (item.title, item.published_at) == (
        "RSS item",
        dt.datetime(2026, 11, 5, 21, 30, tzinfo=dt.UTC),
    )


# Entries that are skipped


@pytest.mark.parametrize(
    ("entry", "reason"),
    [
        pytest.param(_entry(published=None, updated=None), "no published or updated", id="no-date"),
        pytest.param(_entry(link=None), "not an http(s) URL", id="no-link"),
        pytest.param(_entry(link="ftp://example.com/a"), "not an http(s) URL", id="ftp-link"),
        pytest.param(_entry(title=" "), "no title", id="blank-title"),
    ],
)
def test_parse_feed_unusable_entry_is_skipped_with_warning(
    caplog: pytest.LogCaptureFixture, entry: str, reason: str
) -> None:
    """One bad entry is logged and dropped, and the rest of the feed still counts."""
    good = _entry(link="https://example.com/good")

    with caplog.at_level(logging.WARNING):
        items = parse_feed(_atom(entry, good), SOURCE, NOW)

    assert [item.url for item in items] == ["https://example.com/good"]
    assert reason in caplog.text


# Responses that fail the source


def test_parse_feed_html_page_raises_parse_error() -> None:
    """An error page served with status 200 is reported, not read as an empty feed."""
    with pytest.raises(ParseError, match="ircc_news: response is not an RSS or Atom feed"):
        parse_feed(b"<!DOCTYPE html><html><body>Maintenance</body></html>", SOURCE, NOW)


def test_parse_feed_every_entry_unusable_raises_parse_error() -> None:
    """Losing every entry suggests a format change, so the source fails loudly."""
    entries = [_entry(updated=None), _entry(link=None)]

    with pytest.raises(ParseError, match="none of the 2 entries could be used"):
        parse_feed(_atom(*entries), SOURCE, NOW)


def test_parse_feed_feed_without_entries_returns_nothing() -> None:
    """A valid feed that is empty is not an error."""
    assert parse_feed(_atom(), SOURCE, NOW) == ()
