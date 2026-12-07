"""Tests for the page watch source, using saved real pages and small handwritten ones."""

import dataclasses
import datetime as dt
import hashlib
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from tracker.config import Jurisdiction, SourceConfig, SourceType, load_config
from tracker.errors import ParseError
from tracker.sources.page_watch import fetch, parse_page
from tracker.storage import DataFile, Storage, merge_pages

FIXTURES = Path(__file__).parent / "fixtures"
SCHEMAS_DIR = Path(__file__).parents[1] / "schemas"
REPO_CONFIG = Path(__file__).parents[1] / "config" / "sources.yaml"
NOW = dt.datetime(2026, 12, 7, 12, 0, tzinfo=dt.UTC)
LATER = NOW + dt.timedelta(hours=4)
SOURCE = SourceConfig(
    id="page",
    name="A page",
    type=SourceType.PAGE_WATCH,
    jurisdiction=Jurisdiction.ONTARIO,
    url="https://example.com/page",
    enabled=True,
)
OINP_UPDATED_LINE = b"Updated: December 04, 2026"

WATCHED_SOURCES = [
    source for source in load_config(REPO_CONFIG).sources if source.type is SourceType.PAGE_WATCH
]


def _html(main: str, *, head: str = "", outside: str = "") -> bytes:
    """Build a page with the given `<main>` content and optional surroundings."""
    return f"<html><head>{head}</head><body>{outside}<main>{main}</main></body></html>".encode()


def _hash(content: bytes, source: SourceConfig = SOURCE) -> str:
    """Return the content hash that a page gets."""
    return parse_page(content, source, NOW).content_hash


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


# Real pages and the real config


@pytest.mark.parametrize("source", WATCHED_SOURCES, ids=lambda source: source.id)
def test_parse_page_each_configured_watch_works_on_its_fixture(
    tmp_path: Path, source: SourceConfig
) -> None:
    """Every watch in config/sources.yaml finds text in its saved page.

    A mistyped selector therefore fails CI instead of the live run.
    """
    page = parse_page((FIXTURES / f"{source.id}.html").read_bytes(), source, NOW)

    document = {"generated_at": "2026-12-07T12:00:00Z", "pages": merge_pages([], [page])}
    Storage(tmp_path, SCHEMAS_DIR).validate(DataFile.WATCHES, document)
    assert (page.id, page.name, page.url) == (source.id, source.name, source.url)
    assert page.last_checked_at == NOW


@pytest.mark.parametrize(
    ("source", "selector"),
    [(source, selector) for source in WATCHED_SOURCES for selector in source.ignore_selectors],
    ids=lambda value: value if isinstance(value, str) else value.id,
)
def test_config_ignore_selector_matches_its_saved_page(source: SourceConfig, selector: str) -> None:
    """An ignore selector that no longer matches anything is noticed after a redesign."""
    soup = BeautifulSoup((FIXTURES / f"{source.id}.html").read_bytes(), "html.parser")

    assert soup.select(selector)


def test_fetch_downloads_configured_url_and_parses_it() -> None:
    """`fetch` asks the shared client for the source's URL."""
    http = FakeHttp(_html("Text"))

    [page] = fetch(SOURCE, http, NOW).pages  # type: ignore[arg-type]

    assert http.urls == ["https://example.com/page"]
    assert page.snippet == "Text"


# Baseline, unchanged, and changed, on a real page


def test_page_watch_first_fetch_is_a_baseline() -> None:
    """The first run records the page without reporting a change (SPEC F3)."""
    page = parse_page((FIXTURES / "oinp_updates.html").read_bytes(), SOURCE, NOW)

    [stored] = merge_pages([], [page])

    assert (stored["changed_in_last_run"], stored["last_changed_at"]) == (False, None)


def test_page_watch_same_page_later_is_unchanged() -> None:
    """Fetching identical content again changes nothing but the check time."""
    content = (FIXTURES / "oinp_updates.html").read_bytes()
    baseline = merge_pages([], [parse_page(content, SOURCE, NOW)])

    [stored] = merge_pages(baseline, [parse_page(content, SOURCE, LATER)])

    assert (stored["changed_in_last_run"], stored["last_changed_at"]) == (False, None)
    assert stored["content_hash"] == baseline[0]["content_hash"]


def test_page_watch_edited_page_is_a_change() -> None:
    """A new date on the page counts as a change at the time of the check."""
    content = (FIXTURES / "oinp_updates.html").read_bytes()
    edited = content.replace(OINP_UPDATED_LINE, b"Updated: December 08, 2026")
    baseline = merge_pages([], [parse_page(content, SOURCE, NOW)])

    [stored] = merge_pages(baseline, [parse_page(edited, SOURCE, LATER)])

    assert stored["changed_in_last_run"] is True
    assert stored["last_changed_at"] == "2026-12-07T16:00:00Z"


# What the hash covers


def test_parse_page_hash_is_sha256_of_normalized_text() -> None:
    """Markup goes, whitespace collapses, and the rest is hashed (SPEC F3)."""
    page = parse_page(_html("\n  Hello\n\t<b>world</b>&nbsp;!  "), SOURCE, NOW)

    assert page.content_hash == hashlib.sha256(b"Hello world !").hexdigest()


@pytest.mark.parametrize(
    "variant",
    [
        pytest.param(_html("<p>Hello   <b>world</b></p>"), id="spacing-and-tags"),
        pytest.param(_html("Hello world", head="<script>var id = 2;</script>"), id="head-script"),
        pytest.param(_html("Hello world", outside="<nav>Menu</nav>"), id="outside-main"),
        pytest.param(_html("Hello <script>track(1)</script>world"), id="script-in-main"),
        pytest.param(_html("Hello <style>p {}</style>world"), id="style-in-main"),
        pytest.param(_html("Hello <!-- build 7 -->world"), id="comment-in-main"),
    ],
)
def test_parse_page_noise_does_not_change_hash(variant: bytes) -> None:
    """Only visible text inside the selected element counts."""
    assert _hash(variant) == _hash(_html("Hello world"))


def test_parse_page_text_edit_changes_hash() -> None:
    """One changed word is enough."""
    assert _hash(_html("Hello world")) != _hash(_html("Hello there"))


# Selectors


def test_parse_page_ignored_element_is_left_out() -> None:
    """Text in an ignored element affects neither the hash nor the snippet."""
    source = dataclasses.replace(SOURCE, ignore_selectors=(".banner", "time"))
    noisy = _html('<div class="banner">Sale!</div>Hello <time>12:00</time>world')

    page = parse_page(noisy, source, NOW)

    assert page.content_hash == _hash(_html("Hello world"), source)
    assert page.snippet == "Hello world"


def test_parse_page_ignore_selector_can_use_context_outside_match() -> None:
    """Ignore selectors apply to the whole page, so they can mention ancestors of `main`."""
    source = dataclasses.replace(SOURCE, ignore_selectors=("body.home main aside",))
    content = b"<body class='home'><main>Hello <aside>Ad</aside>world</main></body>"

    assert _hash(content, source) == _hash(_html("Hello world"), source)


def test_parse_page_every_match_counts_in_page_order() -> None:
    """A selector that matches several elements watches all of them."""
    source = dataclasses.replace(SOURCE, selector="section")
    content = b"<section>First</section><p>Skipped</p><section>Second</section>"

    assert parse_page(content, source, NOW).snippet == "First Second"


def test_parse_page_missing_selector_raises_parse_error() -> None:
    """A redesigned page without the element fails loudly (SPEC F3)."""
    with pytest.raises(ParseError, match="page: no element matches selector 'main'"):
        parse_page(b"<html><body><div>Text</div></body></html>", SOURCE, NOW)


@pytest.mark.parametrize(
    "main", ["", "   ", "<script>render()</script>", '<div class="x">Only ignored</div>']
)
def test_parse_page_selected_element_without_text_raises_parse_error(main: str) -> None:
    """A page that renders with JavaScript would otherwise always look unchanged."""
    source = dataclasses.replace(SOURCE, ignore_selectors=(".x",))

    with pytest.raises(ParseError, match="selector 'main' matches no text"):
        parse_page(_html(main), source, NOW)


# Snippet


def test_parse_page_long_text_gives_short_snippet() -> None:
    """The snippet is the start of the text, cut on a word and at most 280 characters."""
    page = parse_page(_html("word " * 100), SOURCE, NOW)

    assert len(page.snippet) <= 280
    assert page.snippet.endswith("word…")
