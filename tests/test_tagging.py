"""Tests for keyword tagging."""

import datetime as dt
from pathlib import Path

import pytest

from tracker.config import Jurisdiction, SourceType, TagRule, load_config
from tracker.models import NewsItem
from tracker.sources.feed import parse_feed
from tracker.tagging import Tagger

REPO_CONFIG = Path(__file__).parents[1] / "config" / "sources.yaml"
FIXTURES = Path(__file__).parent / "fixtures"
NOW = dt.datetime(2026, 12, 7, 12, 0, tzinfo=dt.UTC)
RULES = (
    TagRule("express-entry", ("express entry", "CRS")),
    TagRule("pnp", ("provincial nominee", "PNP")),
    TagRule("fees", ("fee", "fees")),
    TagRule("special", ("C++", "(test)")),
)


def _tags(text: str) -> tuple[str, ...]:
    """Tag one piece of text with the test rules."""
    return Tagger(RULES).tags_for(text)


@pytest.mark.parametrize(
    "text",
    [
        "New CRS cut-off",
        "CRS",
        "(CRS)",
        "score: CRS.",
        "CRS-based draw",
        "express entry draw",
        "Express\n  Entry",
    ],
)
def test_tags_for_whole_word_keyword_matches(text: str) -> None:
    """A keyword bounded by spaces, punctuation, or the ends of the text is found."""
    assert _tags(text) == ("express-entry",)


@pytest.mark.parametrize(
    "text",
    ["CRSX update", "XCRS update", "CRS2 update", "CRS_score", "CRSé", "expressentry", "express"],
)
def test_tags_for_keyword_inside_a_longer_word_does_not_match(text: str) -> None:
    """Part of a word is not the keyword, so "CRS" doesn't match "CRSX" (SPEC F4)."""
    assert _tags(text) == ()


@pytest.mark.parametrize("text", ["crs", "Crs", "cRs", "EXPRESS ENTRY", "Express entry"])
def test_tags_for_any_letter_case_matches(text: str) -> None:
    """Matching ignores case (SPEC F4)."""
    assert _tags(text) == ("express-entry",)


def test_tags_for_several_tags_come_in_config_order() -> None:
    """Order follows the config, not the text, so output is stable."""
    assert _tags("Fees for PNP and Express Entry") == ("express-entry", "pnp", "fees")


def test_tags_for_fee_does_not_match_feed_or_coffee() -> None:
    """Short keywords respect word boundaries too."""
    assert _tags("A news feed about coffee") == ()


def test_tags_for_keywords_with_regex_characters_match_literally() -> None:
    """Keywords are text, not patterns."""
    assert _tags("Written in C++ (test)") == ("special",)
    assert _tags("Written in C (tests)") == ()


def test_tags_for_phrase_split_across_texts_does_not_match() -> None:
    """A title ending in "Express" and a summary starting with "Entry" don't make a match."""
    assert Tagger(RULES).tags_for("Express", "Entry draw") == ()


def test_tags_for_missing_summary_is_ignored() -> None:
    """Items without a summary are tagged from the title alone."""
    assert Tagger(RULES).tags_for("PNP draw", None) == ("pnp",)


def test_tag_item_uses_title_and_summary() -> None:
    """A keyword in either field tags the item, and nothing else about it changes."""
    item = NewsItem(
        id="0" * 16,
        source_id="news",
        source_name="News",
        jurisdiction=Jurisdiction.FEDERAL,
        title="New fees announced",
        url="https://example.com/a",
        published_at=NOW,
        first_seen_at=NOW,
        summary="Applies to provincial nominee applicants.",
    )

    tagged = Tagger(RULES).tag(item)

    assert tagged.tags == ("pnp", "fees")
    assert tagged.title == item.title


def test_tag_item_real_config_tags_real_news() -> None:
    """The repo's rules tag the saved IRCC release about the immigration levels plan."""
    config = load_config(REPO_CONFIG)
    [source] = [s for s in config.sources if s.id == "ircc_news"]
    assert source.type is SourceType.FEED
    first = parse_feed((FIXTURES / "ircc_news.xml").read_bytes(), source, NOW)[0]

    assert "levels-plan" in Tagger(config.tagging).tag(first).tags
