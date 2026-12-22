"""Read OINP draws from Ontario's yearly program updates pages (SPEC F5).

Ontario announces each draw in a few sentences, one section per draw, on a separate page
for each year. The wording is regular enough to read with patterns, so the parser is
strict: a section that reports a draw but can't be read fails the whole source, instead of
storing a partial or wrong history. docs/DATA_SOURCES.md lists the wording seen so far.

The pages before `first_year` refuse automated requests, so the draws of those years come
from a saved file instead, the source's `history` (config/oinp_history.json). It is checked
as strictly as a page.
"""

import contextlib
import dataclasses
import datetime as dt
import json
import logging
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from bs4 import BeautifulSoup, Tag

from tracker.config import YEAR_PLACEHOLDER, SourceConfig
from tracker.errors import ConfigError, NotFoundError, ParseError
from tracker.http import HttpClient
from tracker.models import OinpCutoff, OinpDraw
from tracker.sources.base import SourceResult
from tracker.text import collapse_whitespace, truncate

# Each stream's ID and the words that name it, matched with case. One announcement spells
# "International" as "nternational", so the first letter is optional.
STREAMS = {
    "foreign-worker": re.compile(r"\bForeign Worker\b"),
    "international-student": re.compile(r"\bI?nternational Student\b"),
    "in-demand-skills": re.compile(r"\bIn[- ]Demand Skills\b"),
    "masters-graduate": re.compile(r"\bMasters Graduate\b"),
    "phd-graduate": re.compile(r"\bPhD Graduate\b"),
    "workforce-priority": re.compile(r"\bWorkforce Priority\b"),
    "entrepreneur": re.compile(r"\bEntrepreneur stream\b"),
}

# The opening of every announcement: "On April 22, 2026, we issued …".
_ANNOUNCEMENT = re.compile(r"\bOn ([A-Z][a-z]+) (\d{1,2}), (\d{4}),? we issued\b")
# Any sentence that issues invitations, to catch an announcement worded in a new way.
_ISSUED = re.compile(r"\bissued\b[^.]{0,80}?\binvitations\b")
# "674 invitations to apply" or "305 targeted invitations to apply".
_COUNT = re.compile(r"\b(\d[\d,]*) (?:targeted )?invitations to apply\b")
# "a score of 57" or, after a first score in the same sentence, "and 80 and above under".
_SCORE = re.compile(r"\bscore of (\d+)\b|\band (\d+) and above under\b")
# Parts of a stream with their own cut-off: "TEER 0–3", or "candidates in X with a score".
_TEER = re.compile(r"\bTEER (\d)\s*[–-]\s*(\d)\b")
_GROUP = re.compile(r"^(?:Francophones? )?[Cc]andidates in (.+?) with a score\b")
# A date at the start of a section title, as in "December 1: Ontario Workforce …".
_TITLE_DATE = re.compile(r"^[A-Z][a-z]+ \d{1,2}(?:, \d{4})?:\s*")
# A full stop that ends a sentence, but not one inside "p.m." or "n.e.c.".
_SENTENCE_END = re.compile(r"(?<=[a-z0-9)])\.\s+(?=[A-Z])")
_COUNT_FORMAT = re.compile(r"[0-9]{1,3}(,[0-9]{3})+|[0-9]{1,6}")
_MONTHS = {
    name: number
    for number, name in enumerate(
        (
            "January", "February", "March", "April", "May", "June", "July",
            "August", "September", "October", "November", "December",
        ),
        start=1,
    )
}  # fmt: skip

# Limits that catch a misread number. CRS scores go up to 1,200; OINP scores are lower.
MAX_SCORE = 1200
MAX_INVITATIONS = 100_000
MAX_GROUP_LENGTH = 80
MAX_TITLE_LENGTH = 200
MAX_ID_SLUG_LENGTH = 80

# The fields of each draw in a history file, and those a cut-off may have.
_HISTORY_FIELDS = frozenset({"date", "title", "invitations", "streams", "cutoffs"})
_CUTOFF_FIELDS = frozenset({"stream", "score", "group"})

# Navigation inside <main> that repeats section titles without their text.
_IGNORED_SELECTORS = (".breadcrumb-container", ".toc__wrapper")
_HEADINGS = ("h2", "h3", "h4")
_LISTS = ("ul", "ol")

logger = logging.getLogger(__name__)


@dataclass
class _Section:
    """One heading of the page and the text that follows it, a paragraph or item per block."""

    heading: Tag
    blocks: list[str] = field(default_factory=list)


def fetch(source: SourceConfig, http: HttpClient, now: dt.datetime) -> SourceResult:
    """Download every yearly page from `first_year` to this year, and read their draws.

    The draws of earlier years, if the source has a `history` file, are read first, so a
    broken file fails the source before any download.

    Raises:
        FetchError: If a page can't be downloaded. This year's page may not exist yet,
            which counts as no draws.
        ParseError: If a page isn't an updates page, a draw on it can't be read, or the
            history file breaks a rule.
        ConfigError: If the source has no `first_year`, which config.py already rules out.
    """
    if source.first_year is None:
        raise ConfigError(f"{source.id}: oinp_draws sources need a first_year")
    draws: list[OinpDraw] = []
    if source.history is not None:
        draws.extend(read_history(source, source.first_year, Path(source.history)))
    for year in range(source.first_year, now.year + 1):
        url = source.url.replace(YEAR_PLACEHOLDER, str(year))
        try:
            content = http.get(url)
        except NotFoundError:
            # Ontario starts each year's page with the year's first update, so early in the
            # year the page may not exist yet. An earlier year's page always should.
            if year != now.year:
                raise
            logger.info("%s: no page for %d yet, so no draws this year", source.id, year)
            continue
        draws.extend(parse_page(content, year, url))
    return SourceResult(oinp_draws=tuple(draws))


def parse_page(content: bytes, year: int, url: str) -> tuple[OinpDraw, ...]:
    """Read every draw announced on one yearly updates page, in page order.

    Raises:
        ParseError: Naming the page and section at fault.
    """
    main = _main(content, year, url)
    groups: list[list[_Section]] = []
    follows_draw = False
    for section in _sections(main):
        text = " ".join(section.blocks)
        where = f"{url}: section {section.heading.get_text(' ', strip=True)!r:.70}"
        if _ANNOUNCEMENT.search(text):
            groups.append([section])
            follows_draw = True
        elif _ISSUED.search(text):
            raise ParseError(f"{where}: reports invitations in a wording the parser doesn't know")
        elif _score_sentences(section.blocks):
            # A heading such as "Health occupations" can carry the scores of the draw above.
            if not follows_draw:
                raise ParseError(f"{where}: gives scores but doesn't follow a draw")
            groups[-1].append(section)
        else:
            follows_draw = False

    draws = [_draw(group, year, url) for group in groups]
    return _with_unique_ids(draws)


def _main(content: bytes, year: int, url: str) -> Tag:
    """Return the page's `<main>` without its navigation, after checking it is the right page.

    ontario.ca sometimes answers automated requests with a bot check instead of the page,
    which has no `<main>`, so that case gets a clear message.
    """
    mains = BeautifulSoup(content, "html.parser").find_all("main")
    if len(mains) != 1:
        raise ParseError(
            f"{url}: expected one <main>, found {len(mains)}. "
            "ontario.ca may have answered with its bot check instead of the page"
        )
    main: Tag = mains[0]
    for selector in _IGNORED_SELECTORS:
        for element in main.select(selector):
            element.decompose()

    heading = main.find("h1")
    title = collapse_whitespace(heading.get_text(" ")) if heading else ""
    if f"{year} Ontario Immigrant Nominee Program Updates".casefold() not in title.casefold():
        raise ParseError(f"{url}: is not the {year} OINP updates page (heading {title!r:.80})")
    return main


def _sections(main: Tag) -> Iterator[_Section]:
    """Yield each heading with the text of the paragraphs and list items after it."""
    for heading in main.find_all(_HEADINGS):
        section = _Section(heading)
        for sibling in heading.find_next_siblings():
            if sibling.name in _HEADINGS:
                break
            items = sibling.find_all("li") if sibling.name in _LISTS else [sibling]
            section.blocks.extend(text for item in items if (text := _text(item)))
        yield section


def _text(element: Tag) -> str:
    """Return an element's text on one line, minus spaces inline tags leave before punctuation."""
    text = collapse_whitespace(element.get_text(" "))
    return re.sub(r"\(\s+", "(", re.sub(r"\s+([,.;:)])", r"\1", text))


def _draw(group: Sequence[_Section], year: int, url: str) -> OinpDraw:
    """Build one draw from its section and any sub-sections that carry its scores."""
    first = group[0]
    where = f"{url}: section {first.heading.get_text(' ', strip=True)!r:.70}"
    blocks = [block for section in group for block in section.blocks]
    announcement = next(block for block in first.blocks if _ANNOUNCEMENT.search(block))

    streams = _streams(announcement)
    if not streams:
        raise ParseError(f"{where}: names no stream the parser knows")
    cutoffs = _cutoffs(blocks, streams, where)
    # A cut-off can name a stream the opening sentence left out, so list both.
    streams += tuple(dict.fromkeys(c.stream for c in cutoffs if c.stream not in streams))

    title = truncate(_TITLE_DATE.sub("", _text(first.heading)), MAX_TITLE_LENGTH)
    if not title:
        raise ParseError(f"{where}: has no title")
    anchor = first.heading.get("id")
    return OinpDraw(
        id="",
        date=_date(announcement, year, where),
        title=title,
        url=f"{url}#{anchor}" if isinstance(anchor, str) and anchor else url,
        invitations=_invitations(blocks, where),
        streams=streams,
        cutoffs=cutoffs,
    )


def _date(announcement: str, year: int, where: str) -> dt.date:
    """Return the date in "On April 22, 2026, we issued", which must fall in the page's year."""
    match = _ANNOUNCEMENT.search(announcement)
    if match is not None and match[1] in _MONTHS:
        # The pattern allows dates that don't exist, such as February 30.
        with contextlib.suppress(ValueError):
            date = dt.date(int(match[3]), _MONTHS[match[1]], int(match[2]))
            if date.year == year:
                return date
    raise ParseError(f"{where}: has no date in {year} in its opening sentence")


def _invitations(blocks: Sequence[str], where: str) -> int | None:
    """Add up the invitations the announcement reports, or return `None` if it gives no number.

    One announcement can report a number per stream, as in "674 invitations … and 244
    invitations …", so every number in the paragraphs that issue invitations counts.
    """
    numbers = [m[1] for block in blocks if "issued" in block for m in _COUNT.finditer(block)]
    if not numbers:
        return None
    total = 0
    for number in numbers:
        if not _COUNT_FORMAT.fullmatch(number):
            raise ParseError(f"{where}: {number!r:.20} is not a number of invitations")
        total += int(number.replace(",", ""))
    if not 0 < total <= MAX_INVITATIONS:
        raise ParseError(f"{where}: {total} invitations is out of range")
    return total


def _streams(text: str) -> tuple[str, ...]:
    """Return the IDs of the streams `text` names, in the order it names them."""
    found = sorted(
        (match.start(), stream_id)
        for stream_id, pattern in STREAMS.items()
        for match in pattern.finditer(text)
    )
    return tuple(dict.fromkeys(stream_id for _, stream_id in found))


def _score_sentences(blocks: Sequence[str]) -> list[str]:
    """Return the sentences that state who received an invitation by score."""
    sentences = (s for block in blocks for s in _SENTENCE_END.split(block))
    return [s for s in sentences if _SCORE.search(s) and "invitation" in s]


def _cutoffs(blocks: Sequence[str], streams: Sequence[str], where: str) -> tuple[OinpCutoff, ...]:
    """Read every score cut-off in a draw's sentences, without repeats."""
    cutoffs: dict[OinpCutoff, None] = {}
    for sentence in _score_sentences(blocks):
        group = _group(sentence)
        for score, named in _pair_scores(sentence):
            if not named:
                # "Candidates with a score of 89 received an invitation" names no stream,
                # which is only clear when the draw has a single stream.
                if len(streams) != 1:
                    raise ParseError(f"{where}: a score of {score} names no stream")
                named = [streams[0]]
            if not 0 <= score <= MAX_SCORE:
                raise ParseError(f"{where}: a score of {score} is out of range")
            for stream in named:
                cutoffs[OinpCutoff(stream=stream, score=score, group=group)] = None
    return tuple(cutoffs)


def _pair_scores(sentence: str) -> list[tuple[int, list[str]]]:
    """Pair each score in a sentence with the streams it applies to.

    2025 names the stream first ("under the Foreign Worker stream if they had a score of
    54"), and 2026 names the score first ("a score of 57 … under the Foreign Worker stream"),
    so whichever comes first decides which way scores and streams pair up.
    """
    events: list[tuple[int, int | None, str | None]] = [
        (m.start(), int(m[1] or m[2]), None) for m in _SCORE.finditer(sentence)
    ]
    events += [
        (m.start(), None, stream_id)
        for stream_id, pattern in STREAMS.items()
        for m in pattern.finditer(sentence)
    ]
    events.sort(key=lambda event: event[0])
    stream_first = events[0][2] is not None

    pairs: list[tuple[int, list[str]]] = []
    waiting: list[str] = []
    for _, score, stream in events:
        if stream is not None:
            # Stream first: collect streams until their score. Score first: add to the last score.
            (waiting if stream_first or not pairs else pairs[-1][1]).append(stream)
        elif score is not None:
            pairs.append((score, waiting if stream_first else []))
            waiting = []
    return pairs


def _group(sentence: str) -> str | None:
    """Return the part of a stream a cut-off applies to, such as "TEER 4–5", if it names one."""
    if teer := _TEER.search(sentence):
        return f"TEER {teer[1]}–{teer[2]}"
    if group := _GROUP.search(sentence):
        return truncate(group[1], MAX_GROUP_LENGTH)
    return None


def read_history(source: SourceConfig, first_year: int, path: Path) -> tuple[OinpDraw, ...]:
    """Read the saved draws of the years before `first_year` (SPEC §5.5).

    Each draw links to its year's updates page, from the source's URL.

    Raises:
        ParseError: If the file can't be read, or a draw breaks a rule, naming the draw.
    """
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise ParseError(f"{path}: can't read the OINP history: {err}") from err
    entries = data.get("draws") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise ParseError(f'{path}: needs a list of draws under "draws"')
    draws = []
    for number, entry in enumerate(entries, start=1):
        where = f"{path}: draw #{number}"
        if not isinstance(entry, dict) or set(entry) != _HISTORY_FIELDS:
            raise ParseError(f"{where}: needs exactly the fields {sorted(_HISTORY_FIELDS)}")
        date = _history_date(entry["date"], first_year, where)
        streams = _history_streams(entry["streams"], where)
        draws.append(
            OinpDraw(
                id="",
                date=date,
                title=_history_title(entry["title"], where),
                url=source.url.replace(YEAR_PLACEHOLDER, str(date.year)),
                invitations=_history_invitations(entry["invitations"], where),
                streams=streams,
                cutoffs=_history_cutoffs(entry["cutoffs"], streams, where),
            )
        )
    return _with_unique_ids(draws)


def _history_date(value: object, first_year: int, where: str) -> dt.date:
    """Return a saved draw's "YYYY-MM-DD" date, which must fall before `first_year`."""
    with contextlib.suppress(TypeError, ValueError):
        date = dt.date.fromisoformat(value)  # type: ignore[arg-type]
        if value == date.isoformat() and date.year < first_year:
            return date
    raise ParseError(f"{where}: date must be a YYYY-MM-DD date before {first_year}, got {value!r}")


def _history_title(value: object, where: str) -> str:
    """Return a saved draw's title, which must be text of at most MAX_TITLE_LENGTH."""
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_TITLE_LENGTH:
        raise ParseError(f"{where}: title must be text of 1 to {MAX_TITLE_LENGTH} characters")
    return value


def _history_invitations(value: object, where: str) -> int | None:
    """Return a saved draw's invitations: a whole number in range, or `None` if unknown."""
    if value is None:
        return None
    # bool is a kind of int in Python, so rule it out by name.
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= MAX_INVITATIONS:
        raise ParseError(f"{where}: invitations must be 1 to {MAX_INVITATIONS} or null")
    return value


def _history_streams(value: object, where: str) -> tuple[str, ...]:
    """Return a saved draw's streams: known stream IDs, at least one, none twice."""
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(stream, str) and stream in STREAMS for stream in value)
        or len(set(value)) != len(value)
    ):
        raise ParseError(f"{where}: streams must list known stream IDs, got {value!r}")
    return tuple(value)


def _history_cutoffs(value: object, streams: Sequence[str], where: str) -> tuple[OinpCutoff, ...]:
    """Return a saved draw's cut-offs, each for one of its streams."""
    if not isinstance(value, list):
        raise ParseError(f"{where}: cutoffs must be a list")
    return tuple(_history_cutoff(entry, streams, where) for entry in value)


def _history_cutoff(value: object, streams: Sequence[str], where: str) -> OinpCutoff:
    """Return one saved cut-off: a stream of the draw, a score in range, and maybe a group."""
    if not isinstance(value, Mapping) or not {"stream", "score"} <= set(value) <= _CUTOFF_FIELDS:
        raise ParseError(f"{where}: a cut-off needs a stream and a score, and may have a group")
    stream, score, group = value["stream"], value["score"], value.get("group")
    if stream not in streams:
        raise ParseError(f"{where}: cut-off for {stream!r}, which isn't one of its streams")
    if isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= MAX_SCORE:
        raise ParseError(f"{where}: score must be 0 to {MAX_SCORE}, got {score!r}")
    if group is not None and (
        not isinstance(group, str) or not group.strip() or len(group) > MAX_GROUP_LENGTH
    ):
        raise ParseError(f"{where}: group must be text of 1 to {MAX_GROUP_LENGTH} characters")
    return OinpCutoff(stream=stream, score=score, group=group)


def _with_unique_ids(draws: Sequence[OinpDraw]) -> tuple[OinpDraw, ...]:
    """Give each draw an ID made of its date and title, numbering any repeats on a page."""
    seen: dict[str, int] = {}
    named = []
    for draw in draws:
        slug = re.sub(r"[^a-z0-9]+", "-", draw.title.casefold()).strip("-")[:MAX_ID_SLUG_LENGTH]
        base = f"{draw.date.isoformat()}-{slug.rstrip('-')}"
        seen[base] = seen.get(base, 0) + 1
        draw_id = base if seen[base] == 1 else f"{base}-{seen[base]}"
        named.append(dataclasses.replace(draw, id=draw_id))
    return tuple(named)
