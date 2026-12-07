"""Tag news items using whole-word, case-insensitive keyword rules from the config."""

import dataclasses
import re
from collections.abc import Iterable

from tracker.config import TagRule
from tracker.models import NewsItem


class Tagger:
    """Assigns tags to news items by keyword (SPEC F4). Build it once per run."""

    def __init__(self, rules: Iterable[TagRule]) -> None:
        """Compile one pattern per tag, keeping the config's order."""
        self._patterns = [(rule.tag, _compile(rule.keywords)) for rule in rules]

    def tags_for(self, *texts: str | None) -> tuple[str, ...]:
        """Return the tags whose keywords appear in any of `texts`, in config order.

        Each text is searched on its own, so a phrase can't match across two of them.
        """
        present = [text for text in texts if text]
        return tuple(
            tag for tag, pattern in self._patterns if any(pattern.search(t) for t in present)
        )

    def tag(self, item: NewsItem) -> NewsItem:
        """Return `item` with tags found in its title and summary."""
        return dataclasses.replace(item, tags=self.tags_for(item.title, item.summary))


def _compile(keywords: Iterable[str]) -> re.Pattern[str]:
    """Build a pattern matching any keyword as a whole word or phrase, ignoring case.

    A keyword can't touch a letter, digit, or underscore on either side, so "CRS" doesn't
    match "CRSX". Spaces inside a phrase match any run of whitespace.
    """
    alternatives = (r"\s+".join(re.escape(word) for word in k.split()) for k in keywords)
    return re.compile(rf"(?<!\w)(?:{'|'.join(alternatives)})(?!\w)", re.IGNORECASE)
