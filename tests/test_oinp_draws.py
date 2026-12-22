"""Tests for the OINP draws source, using saved excerpts of the yearly pages and small pages."""

import datetime as dt
import json
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

import pytest

from tracker.config import Jurisdiction, SourceConfig, SourceType, load_config
from tracker.errors import ConfigError, FetchError, NotFoundError, ParseError
from tracker.models import OinpCutoff, OinpDraw
from tracker.sources.oinp_draws import fetch, parse_page, read_history
from tracker.storage import DataFile, Storage, sort_oinp_draws

FIXTURES = Path(__file__).parent / "fixtures"
REPO_ROOT = Path(__file__).parents[1]
SCHEMAS_DIR = REPO_ROOT / "schemas"
SOURCE = SourceConfig(
    id="oinp_draws",
    name="OINP draws",
    type=SourceType.OINP_DRAWS,
    jurisdiction=Jurisdiction.ONTARIO,
    url="https://example.com/{year}-updates",
    enabled=True,
    first_year=2025,
)
URL_2025 = "https://example.com/2025-updates"
URL_2026 = "https://example.com/2026-updates"
URL_2027 = "https://example.com/2027-updates"
PAGE_2025 = (FIXTURES / "oinp_draws_2025.html").read_bytes()
PAGE_2026 = (FIXTURES / "oinp_draws_2026.html").read_bytes()
# A time in 2026 after the newest saved draw, so the source reads the 2025 and 2026 pages.
DECEMBER_2026 = dt.datetime(2026, 12, 17, 12, 0, tzinfo=dt.UTC)

# Wording used by the small pages, copied from real announcements.
STREAMS_SENTENCE = (
    "On May 4, 2026, we issued 300 invitations to apply to candidates who may qualify under "
    "the Employer Job Offer: Foreign Worker, International Student or In-Demand Skills streams."
)
FOREIGN_WORKER_SENTENCE = (
    "On May 4, 2026, we issued 15 invitations to apply to candidates who may qualify under "
    "the Employer Job Offer: Foreign Worker stream."
)


class FakeHttp:
    """Stand-in for `HttpClient` that serves fixed responses by URL and records requests."""

    def __init__(self, responses: Mapping[str, bytes | Exception]) -> None:
        """Serve each URL's response, raising it if it is an exception."""
        self.responses = responses
        self.urls: list[str] = []

    def get(self, url: str) -> bytes:
        """Record the URL, then return or raise its response."""
        self.urls.append(url)
        response = self.responses[url]
        if isinstance(response, Exception):
            raise response
        return response


def _page(*sections: str, year: int = 2026, title: str | None = None) -> bytes:
    """Build a small updates page for `year` that holds `sections`."""
    heading = title or f"{year} Ontario Immigrant Nominee Program Updates"
    return f"<html><body><main><h1>{heading}</h1>{''.join(sections)}</main></body></html>".encode()


def _section(*paragraphs: str, title: str = "Physicians invited", anchor: str = "may4-0") -> str:
    """Build one section: a heading with an ID, then a paragraph per argument."""
    body = "".join(f"<p>{paragraph}</p>" for paragraph in paragraphs)
    id_attribute = f' id="{anchor}"' if anchor else ""
    return f"<h4{id_attribute}>{title}</h4>{body}"


def _parse(*sections: str, year: int = 2026) -> tuple[OinpDraw, ...]:
    """Parse a small page for `year`."""
    return parse_page(_page(*sections, year=year), year, URL_2026)


def _by_url(draws: tuple[OinpDraw, ...]) -> dict[str, OinpDraw]:
    """Index draws by the section anchor at the end of their URL."""
    return {draw.url.rsplit("#", 1)[-1]: draw for draw in draws}


# Real pages


def test_parse_page_2026_fixture_reads_every_draw() -> None:
    """All 27 draws of 2026 are read, and the notices between them are skipped."""
    draws = parse_page(PAGE_2026, 2026, URL_2026)

    assert len(draws) == 27
    assert sum(draw.invitations or 0 for draw in draws) == 16614
    assert {draw.date.year for draw in draws} == {2026}


def test_parse_page_2025_fixture_reads_every_draw() -> None:
    """All 19 draws of 2025 are read, including those without a number or a score."""
    draws = parse_page(PAGE_2025, 2025, URL_2025)

    assert len(draws) == 19
    assert sum(draw.invitations or 0 for draw in draws) == 10959
    assert {draw.date.year for draw in draws} == {2025}


def test_parse_page_fixture_workforce_priority_draw_has_a_cutoff_per_teer() -> None:
    """A heading's leading date is dropped from the title, and the URL points at the section."""
    draw = _by_url(parse_page(PAGE_2026, 2026, URL_2026))["dec1-0"]

    assert draw == OinpDraw(
        id="2026-12-01-ontario-workforce-priority-stream-candidates-in-healthcare-occupations-invited",
        date=dt.date(2026, 12, 1),
        title="Ontario Workforce Priority Stream: Candidates in Healthcare occupations invited",
        url=f"{URL_2026}#dec1-0",
        invitations=1069,
        streams=("workforce-priority",),
        cutoffs=(
            OinpCutoff("workforce-priority", 89, "TEER 0–3"),
            OinpCutoff("workforce-priority", 83, "TEER 4–5"),
        ),
    )


def test_parse_page_fixture_score_first_sentence_pairs_scores_with_streams() -> None:
    """2026 wording: "a score of 50 … under the Foreign Worker stream, and 80 … under …"."""
    draw = _by_url(parse_page(PAGE_2026, 2026, URL_2026))["february18-0"]

    assert draw.cutoffs == (
        OinpCutoff("foreign-worker", 50),
        OinpCutoff("international-student", 80),
    )


def test_parse_page_fixture_stream_first_sentence_pairs_streams_with_scores() -> None:
    """2025 wording: "under the Foreign Worker stream if they had a score of 49 …, and …"."""
    draw = _by_url(parse_page(PAGE_2025, 2025, URL_2025))["December10-0"]

    assert draw.cutoffs == (
        OinpCutoff("foreign-worker", 49),
        OinpCutoff("international-student", 73),
    )


def test_parse_page_fixture_counts_per_stream_are_added() -> None:
    """A number per stream, "674 invitations … and 244 invitations …", adds up to 918."""
    draw = _by_url(parse_page(PAGE_2026, 2026, URL_2026))["april22-0"]

    assert draw.invitations == 918
    assert draw.streams == ("masters-graduate", "phd-graduate")


def test_parse_page_fixture_scores_under_next_heading_belong_to_draw_above() -> None:
    """On June 3, 2025 a "Health occupations" heading holds the scores of the draw above it."""
    draw = _by_url(parse_page(PAGE_2025, 2025, URL_2025))["june3-3"]

    assert draw.invitations is None
    assert draw.cutoffs == (
        OinpCutoff("foreign-worker", 68),
        OinpCutoff("international-student", 68),
        OinpCutoff("in-demand-skills", 34),
    )


def test_parse_page_fixture_occupation_groups_keep_their_names() -> None:
    """A sentence such as "Candidates in X occupations with a score of 35" names a group."""
    draw = _by_url(parse_page(PAGE_2026, 2026, URL_2026))["april18-0"]

    assert draw.cutoffs == (
        OinpCutoff("in-demand-skills", 35, "agriculture-related occupations"),
        OinpCutoff("in-demand-skills", 36, "other priority occupations"),
    )


def test_parse_page_fixture_misspelled_stream_is_recognized() -> None:
    """One announcement spells the stream "nternational Student"."""
    draw = _by_url(parse_page(PAGE_2026, 2026, URL_2026))["april23-2"]

    assert draw.streams == ("foreign-worker", "international-student", "in-demand-skills")


@pytest.mark.parametrize(("page", "year"), [(PAGE_2025, 2025), (PAGE_2026, 2026)])
def test_parse_page_fixture_ids_are_unique(page: bytes, year: int) -> None:
    """Every draw on a page gets its own ID."""
    draws = parse_page(page, year, URL_2026)

    assert len({draw.id for draw in draws}) == len(draws)


def test_parse_page_fixture_output_validates_against_schema(tmp_path: Path) -> None:
    """Both saved pages together become valid oinp_draws.json content."""
    draws = parse_page(PAGE_2025, 2025, URL_2025) + parse_page(PAGE_2026, 2026, URL_2026)
    document = {"generated_at": "2026-12-17T12:00:00Z", "draws": sort_oinp_draws(draws)}

    Storage(tmp_path, SCHEMAS_DIR).validate(DataFile.OINP_DRAWS, document)


# Small pages: accepted variations


def test_parse_page_score_without_stream_goes_to_the_only_stream() -> None:
    """A score sentence that names no stream applies to the draw's only stream."""
    score = "Candidates with a score of 43 and above received an invitation."

    (draw,) = _parse(_section(FOREIGN_WORKER_SENTENCE, score))

    assert draw.cutoffs == (OinpCutoff("foreign-worker", 43),)


def test_parse_page_same_title_on_same_day_gets_numbered_id() -> None:
    """Two sections with one title on one day still get different IDs."""
    first = _section(FOREIGN_WORKER_SENTENCE, anchor="may4-0")
    second = _section(FOREIGN_WORKER_SENTENCE, anchor="may4-1")

    draws = _parse(first, second)

    assert [draw.id for draw in draws] == [
        "2026-05-04-physicians-invited",
        "2026-05-04-physicians-invited-2",
    ]


def test_parse_page_heading_without_id_links_to_the_page() -> None:
    """Without an anchor to point at, the link goes to the top of the page."""
    (draw,) = _parse(_section(FOREIGN_WORKER_SENTENCE, anchor=""))

    assert draw.url == URL_2026


def test_parse_page_notice_without_invitations_is_skipped() -> None:
    """A section that doesn't report a draw isn't one, even if it mentions scores."""
    notice = _section(
        "Registrants who earned $80,000 will now receive 10 points under this scoring factor.",
        title="Update to a scoring factor",
    )

    assert _parse(notice) == ()


# Small pages: errors


@pytest.mark.parametrize(
    ("sections", "message"),
    [
        pytest.param(
            [_section("Today we issued 300 invitations to apply to candidates.")],
            "wording the parser doesn't know",
            id="unknown-wording",
        ),
        pytest.param(
            [_section("On May 4, 2026, we issued 300 invitations to apply under a new stream.")],
            "names no stream the parser knows",
            id="unknown-stream",
        ),
        pytest.param(
            [_section(FOREIGN_WORKER_SENTENCE.replace("2026", "2025"))],
            "no date in 2026",
            id="date-in-other-year",
        ),
        pytest.param(
            [_section(FOREIGN_WORKER_SENTENCE.replace("May 4", "February 30"))],
            "no date in 2026",
            id="impossible-date",
        ),
        pytest.param(
            [_section(STREAMS_SENTENCE, "Candidates with a score of 50 received an invitation.")],
            "a score of 50 names no stream",
            id="score-without-stream",
        ),
        pytest.param(
            [_section("Candidates with a score of 50 received an invitation.")],
            "doesn't follow a draw",
            id="scores-without-draw",
        ),
        pytest.param(
            [
                _section(
                    FOREIGN_WORKER_SENTENCE, "Candidates with a score of 1500 got an invitation."
                )
            ],
            "out of range",
            id="score-too-high",
        ),
        pytest.param(
            [_section(FOREIGN_WORKER_SENTENCE.replace("15 invitations", "200,000 invitations"))],
            "out of range",
            id="too-many-invitations",
        ),
        pytest.param(
            [_section(FOREIGN_WORKER_SENTENCE.replace("15 invitations", "1,23 invitations"))],
            "is not a number of invitations",
            id="malformed-number",
        ),
        pytest.param(
            [_section(FOREIGN_WORKER_SENTENCE, title="May 4: ")],
            "has no title",
            id="no-title",
        ),
    ],
)
def test_parse_page_unreadable_draw_raises_parse_error(sections: list[str], message: str) -> None:
    """A section that reports a draw but can't be read fails the page, naming the section."""
    with pytest.raises(ParseError, match=message):
        _parse(*sections)


def test_parse_page_bot_check_instead_of_page_raises_parse_error() -> None:
    """ontario.ca sometimes answers with a bot check page, which has no <main>."""
    challenge = b"<html><body><script>verify()</script></body></html>"

    with pytest.raises(ParseError, match="bot check"):
        parse_page(challenge, 2026, URL_2026)


def test_parse_page_other_years_page_raises_parse_error() -> None:
    """A page for another year, such as after a redirect, isn't read as this year's."""
    with pytest.raises(ParseError, match="is not the 2026 OINP updates page"):
        parse_page(PAGE_2025, 2026, URL_2026)


# Fetching


def test_fetch_reads_every_year_from_first_year_to_now() -> None:
    """Each yearly page is downloaded once, oldest first, and all their draws are returned."""
    http = FakeHttp({URL_2025: PAGE_2025, URL_2026: PAGE_2026})

    result = fetch(SOURCE, http, DECEMBER_2026)  # type: ignore[arg-type]

    assert http.urls == [URL_2025, URL_2026]
    assert len(result.oinp_draws) == 19 + 27
    assert result.count == 46


def test_fetch_missing_page_for_this_year_means_no_draws_yet() -> None:
    """Until Ontario's first draw of the year, that year's page doesn't exist."""
    responses = {URL_2025: PAGE_2025, URL_2026: PAGE_2026, URL_2027: NotFoundError("HTTP 404")}
    http = FakeHttp(responses)

    result = fetch(SOURCE, http, dt.datetime(2027, 1, 5, tzinfo=dt.UTC))  # type: ignore[arg-type]

    assert http.urls == [URL_2025, URL_2026, URL_2027]
    assert len(result.oinp_draws) == 46


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(NotFoundError("GET failed: HTTP 404"), id="missing-past-page"),
        pytest.param(FetchError("GET failed: HTTP 403"), id="refused"),
    ],
)
def test_fetch_past_page_failure_fails_the_source(error: FetchError) -> None:
    """Without a past year's page, the history would have a gap, so the source fails."""
    http = FakeHttp({URL_2025: error, URL_2026: PAGE_2026})

    with pytest.raises(FetchError, match="GET failed"):
        fetch(SOURCE, http, DECEMBER_2026)  # type: ignore[arg-type]


def test_fetch_this_years_page_refused_fails_the_source() -> None:
    """Only a missing page means "no draws yet". Any other failure is an error."""
    http = FakeHttp({URL_2025: PAGE_2025, URL_2026: FetchError("GET failed: HTTP 403")})

    with pytest.raises(FetchError, match="HTTP 403"):
        fetch(SOURCE, http, DECEMBER_2026)  # type: ignore[arg-type]


def test_fetch_source_without_first_year_raises_config_error() -> None:
    """config.py requires first_year, so this guards against a source built in code."""
    source = SourceConfig(**{**SOURCE.__dict__, "first_year": None})

    with pytest.raises(ConfigError, match="first_year"):
        fetch(source, FakeHttp({}), DECEMBER_2026)  # type: ignore[arg-type]


# History: the saved draws of the years before first_year


def _history_draw(**changes: object) -> dict[str, object]:
    """Build a valid saved draw, as config/oinp_history.json stores it, with some changes."""
    draw: dict[str, object] = {
        "date": "2024-10-08",
        "title": "Employer Job Offer: Foreign Worker stream: Targeted draw for skilled trades",
        "invitations": 885,
        "streams": ["foreign-worker"],
        "cutoffs": [{"stream": "foreign-worker", "score": 48}],
    }
    draw.update(changes)
    return draw


def _history_file(tmp_path: Path, *draws: object) -> Path:
    """Write a history file holding the given draws, and return its path."""
    path = tmp_path / "oinp_history.json"
    path.write_text(json.dumps({"about": "Test draws.", "draws": list(draws)}), encoding="utf-8")
    return path


def test_fetch_reads_the_history_with_the_yearly_pages(tmp_path: Path) -> None:
    """Saved draws of earlier years join the draws read from the pages (SPEC F5)."""
    path = _history_file(tmp_path, _history_draw(), _history_draw(date="2021-07-07"))
    source = SourceConfig(**{**SOURCE.__dict__, "history": str(path)})
    http = FakeHttp({URL_2025: PAGE_2025, URL_2026: PAGE_2026})

    result = fetch(source, http, DECEMBER_2026)  # type: ignore[arg-type]

    assert http.urls == [URL_2025, URL_2026]
    assert len(result.oinp_draws) == 2 + 19 + 27
    first = result.oinp_draws[0]
    slug = "employer-job-offer-foreign-worker-stream-targeted-draw-for-skilled-trades"
    assert first.id == f"2024-10-08-{slug}"
    assert first.url == "https://example.com/2024-updates"
    assert first.cutoffs == (OinpCutoff(stream="foreign-worker", score=48),)
    assert result.oinp_draws[1].url == "https://example.com/2021-updates"


def test_read_history_keeps_unknown_counts_groups_and_repeats(tmp_path: Path) -> None:
    """A saved draw may have no number or no score, and a repeat on one day gets numbered."""
    cutoff = {"stream": "entrepreneur", "score": 137, "group": "Top scores"}
    path = _history_file(
        tmp_path,
        _history_draw(invitations=None, cutoffs=[]),
        _history_draw(invitations=None, cutoffs=[]),
        _history_draw(title="Entrepreneur stream draw", streams=["entrepreneur"], cutoffs=[cutoff]),
    )

    draws = read_history(SOURCE, 2025, path)

    assert [d.invitations for d in draws] == [None, None, 885]
    assert draws[1].id == f"{draws[0].id}-2"
    assert draws[2].cutoffs == (OinpCutoff(stream="entrepreneur", score=137, group="Top scores"),)


@pytest.mark.parametrize(
    ("draw", "message"),
    [
        pytest.param("2024-10-08", "needs exactly the fields", id="not-an-object"),
        pytest.param({**_history_draw(), "id": "x"}, "needs exactly the fields", id="extra-field"),
        pytest.param(
            {k: v for k, v in _history_draw().items() if k != "title"},
            "needs exactly the fields",
            id="missing-field",
        ),
        pytest.param(_history_draw(date="2025-01-15"), "before 2025", id="in-first-year"),
        pytest.param(_history_draw(date="2024-2-1"), "YYYY-MM-DD", id="short-date"),
        pytest.param(_history_draw(date="2024-02-30"), "YYYY-MM-DD", id="impossible-date"),
        pytest.param(_history_draw(date=20241008), "YYYY-MM-DD", id="date-as-number"),
        pytest.param(_history_draw(title=" "), "title must be", id="blank-title"),
        pytest.param(_history_draw(title="x" * 201), "title must be", id="long-title"),
        pytest.param(_history_draw(invitations=0), "invitations must be", id="no-invitations"),
        pytest.param(_history_draw(invitations=True), "invitations must be", id="bool-count"),
        pytest.param(_history_draw(invitations="885"), "invitations must be", id="count-text"),
        pytest.param(_history_draw(streams=[]), "streams must list", id="no-streams"),
        pytest.param(_history_draw(streams=["skilled-worker"]), "streams must", id="unknown"),
        pytest.param(
            _history_draw(streams=["foreign-worker", "foreign-worker"]),
            "streams must list",
            id="repeated-stream",
        ),
        pytest.param(_history_draw(cutoffs={}), "cutoffs must be a list", id="cutoffs-object"),
        pytest.param(
            _history_draw(cutoffs=[{"stream": "foreign-worker"}]),
            "needs a stream and a score",
            id="no-score",
        ),
        pytest.param(
            _history_draw(cutoffs=[{"stream": "phd-graduate", "score": 40}]),
            "isn't one of its streams",
            id="other-stream",
        ),
        pytest.param(
            _history_draw(cutoffs=[{"stream": "foreign-worker", "score": 1201}]),
            "score must be",
            id="score-too-high",
        ),
        pytest.param(
            _history_draw(cutoffs=[{"stream": "foreign-worker", "score": 48, "group": ""}]),
            "group must be",
            id="blank-group",
        ),
    ],
)
def test_read_history_broken_draw_raises_parse_error(
    tmp_path: Path, draw: object, message: str
) -> None:
    """A saved draw that breaks a rule fails the source, naming the draw, as a page would."""
    path = _history_file(tmp_path, _history_draw(), draw)

    with pytest.raises(ParseError, match=f"draw #2: .*{message}"):
        read_history(SOURCE, 2025, path)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        pytest.param(None, "can't read", id="missing-file"),
        pytest.param("{", "can't read", id="not-json"),
        pytest.param('{"draws": {}}', "needs a list of draws", id="draws-not-a-list"),
        pytest.param("[]", "needs a list of draws", id="not-an-object"),
    ],
)
def test_read_history_unreadable_file_raises_parse_error(
    tmp_path: Path, content: str | None, message: str
) -> None:
    """A missing or malformed history file fails the source with the file's name."""
    path = tmp_path / "oinp_history.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")

    with pytest.raises(ParseError, match=message):
        read_history(SOURCE, 2025, path)


def test_fetch_broken_history_fails_before_any_download(tmp_path: Path) -> None:
    """The history is read first, so a broken file costs no requests."""
    source = SourceConfig(**{**SOURCE.__dict__, "history": str(tmp_path / "missing.json")})
    http = FakeHttp({URL_2025: PAGE_2025, URL_2026: PAGE_2026})

    with pytest.raises(ParseError, match="can't read"):
        fetch(source, http, DECEMBER_2026)  # type: ignore[arg-type]
    assert http.urls == []


def test_committed_history_reads_cleanly_and_keeps_its_totals(tmp_path: Path) -> None:
    """config/oinp_history.json passes every rule, and holds the 2021 to 2024 draws as saved."""
    config = load_config(REPO_ROOT / "config" / "sources.yaml")
    source = next(s for s in config.sources if s.type is SourceType.OINP_DRAWS)
    assert source.history is not None
    assert source.first_year is not None

    draws = read_history(source, source.first_year, REPO_ROOT / source.history)

    # The totals of the rows copied from Ontario's invitations page (docs/DATA_SOURCES.md).
    totals: Counter[int] = Counter()
    for draw in draws:
        totals[draw.date.year] += draw.invitations or 0
    assert totals == {2021: 7_526, 2022: 8_805, 2023: 17_179, 2024: 22_024}
    assert len(draws) == 157
    assert len({draw.id for draw in draws}) == len(draws)
    document = {"generated_at": "2026-12-17T12:00:00Z", "draws": sort_oinp_draws(draws)}
    Storage(tmp_path, SCHEMAS_DIR).validate(DataFile.OINP_DRAWS, document)
