"""Tests for the shared text helpers."""

import pytest

from tracker.text import collapse_whitespace, truncate


def test_collapse_whitespace_all_kinds_become_single_spaces() -> None:
    """Tabs, newlines, and non-breaking spaces count as whitespace."""
    assert collapse_whitespace("  one\t two\n\u00a0three  ") == "one two three"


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
