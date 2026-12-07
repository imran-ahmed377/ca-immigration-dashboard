"""Parse the IRCC Express Entry rounds JSON into draws, with strict field validation."""

import contextlib
import datetime as dt
import json
import re

from tracker.config import SourceConfig
from tracker.errors import ParseError
from tracker.http import HttpClient
from tracker.models import Draw
from tracker.sources.base import SourceResult

# Field names in IRCC's undocumented file, confirmed on 2026-12-07 (docs/DATA_SOURCES.md).
ROUNDS_KEY = "rounds"
ROUND_FIELD = "drawNumber"
DATE_FIELD = "drawDate"
CATEGORY_FIELD = "drawName"
INVITATIONS_FIELD = "drawSize"
CRS_FIELD = "drawCRS"

# Formats allowed by schemas/draws.schema.json, plus thousands separators in counts. Length
# caps keep absurd values from reaching int(), which refuses strings over 4,300 digits.
_ROUND_PATTERN = re.compile(r"[1-9][0-9]{0,5}[a-z]?")
_DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_COUNT_PATTERN = re.compile(r"[0-9]{1,3}(,[0-9]{3}){1,2}|[0-9]{1,9}")


def fetch(source: SourceConfig, http: HttpClient, now: dt.datetime) -> SourceResult:
    """Download and parse the rounds file.

    `now` isn't needed, but every source's `fetch` takes it so they share one signature.

    Raises:
        FetchError: If the download fails.
        ParseError: If anything in the file is not in the expected format.
    """
    return SourceResult(draws=parse_draws(http.get(source.url), source))


def parse_draws(content: bytes, source: SourceConfig) -> tuple[Draw, ...]:
    """Turn the rounds file into draws, in file order.

    The file is undocumented, so one unexpected value rejects the whole file instead of
    storing a partial or wrong history.

    Raises:
        ParseError: Naming the round and field at fault.
    """
    # ValueError covers both malformed JSON and bytes that aren't UTF-8.
    try:
        data: object = json.loads(content)
    except ValueError as err:
        raise ParseError(f"{source.id}: response is not valid JSON") from err

    rounds = data.get(ROUNDS_KEY) if isinstance(data, dict) else None
    if not isinstance(rounds, list) or not rounds:
        raise ParseError(f"{source.id}: response has no {ROUNDS_KEY!r} list with entries")

    draws = tuple(_parse_round(raw, f"{source.id}: round #{n}") for n, raw in enumerate(rounds, 1))

    # A repeated number would silently replace another round when stored.
    seen: set[str] = set()
    for draw in draws:
        if draw.round in seen:
            raise ParseError(f"{source.id}: round {draw.round!r} appears more than once")
        seen.add(draw.round)
    return draws


def _parse_round(raw: object, where: str) -> Draw:
    """Convert one round. `where` locates it in error messages."""
    if not isinstance(raw, dict):
        raise ParseError(f"{where}: is not a JSON object")

    number = _text(raw, ROUND_FIELD, where)
    if not _ROUND_PATTERN.fullmatch(number):
        raise ParseError(f"{where}: {ROUND_FIELD} {number!r:.40} is not a round number")
    where = f"{where} ({ROUND_FIELD} {number!r})"

    category = _text(raw, CATEGORY_FIELD, where).strip()
    if not category:
        raise ParseError(f"{where}: {CATEGORY_FIELD} is empty")

    return Draw(
        round=number,
        date=_date(_text(raw, DATE_FIELD, where), where),
        category=category,
        invitations=_count(_text(raw, INVITATIONS_FIELD, where), INVITATIONS_FIELD, where),
        crs_cutoff=_count(_text(raw, CRS_FIELD, where), CRS_FIELD, where),
    )


def _text(raw: dict[str, object], field: str, where: str) -> str:
    """Return a field as text. Whole numbers are accepted too, since they mean the same."""
    if field not in raw:
        raise ParseError(f"{where}: missing {field}")
    value = raw[field]
    if isinstance(value, bool) or not isinstance(value, str | int):
        raise ParseError(f"{where}: {field} {value!r:.40} is not text or a whole number")
    return str(value)


def _count(value: str, field: str, where: str) -> int:
    """Parse a non-negative whole number, allowing thousands separators such as "1,500"."""
    if not _COUNT_PATTERN.fullmatch(value):
        raise ParseError(f"{where}: {field} {value!r:.40} is not a whole number")
    return int(value.replace(",", ""))


def _date(value: str, where: str) -> dt.date:
    """Parse a `YYYY-MM-DD` date that exists on the calendar."""
    if _DATE_PATTERN.fullmatch(value):
        # The pattern allows dates that don't exist, such as 2026-02-30.
        with contextlib.suppress(ValueError):
            return dt.date.fromisoformat(value)
    raise ParseError(f"{where}: {DATE_FIELD} {value!r:.40} is not a YYYY-MM-DD date")
