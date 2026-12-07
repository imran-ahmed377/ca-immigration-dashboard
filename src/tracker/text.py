"""Plain-text helpers shared by the sources: whitespace cleanup and word-boundary truncation."""

ELLIPSIS = "…"


def collapse_whitespace(text: str) -> str:
    """Replace every run of whitespace, including non-breaking spaces, with one space."""
    return " ".join(text.split())


def truncate(text: str, limit: int) -> str:
    """Shorten `text` to at most `limit` characters, cutting at a word boundary.

    Shortened text ends with an ellipsis. A single word longer than the limit is cut.
    Expects text whose whitespace is already collapsed.
    """
    if len(text) <= limit:
        return text
    room = limit - len(ELLIPSIS)
    head = text[:room]
    # Step back to the last full word, unless the cut already falls just before a space.
    if text[room] != " " and " " in head:
        head = head.rsplit(" ", 1)[0]
    return head.rstrip(" ,;:") + ELLIPSIS
