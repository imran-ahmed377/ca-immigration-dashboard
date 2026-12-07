"""Tests for the Express Entry source, using the saved rounds file and small payloads."""

import datetime as dt
import json
from pathlib import Path

import pytest

from tracker.config import Jurisdiction, SourceConfig, SourceType
from tracker.errors import ParseError
from tracker.models import Draw
from tracker.sources.ee_draws import fetch, parse_draws
from tracker.storage import DataFile, Storage, merge_draws

FIXTURE = Path(__file__).parent / "fixtures" / "ee_draws.json"
SCHEMAS_DIR = Path(__file__).parents[1] / "schemas"
SOURCE = SourceConfig(
    id="ee_draws",
    name="Express Entry rounds of invitations",
    type=SourceType.EE_DRAWS,
    jurisdiction=Jurisdiction.FEDERAL,
    url="https://example.com/ee.json",
    enabled=True,
)


def _round(**changes: object) -> dict[str, object]:
    """Build one round as IRCC writes it, with some fields changed."""
    valid: dict[str, object] = {
        "drawNumber": "457",
        "drawDate": "2026-12-07",
        "drawName": "Provincial Nominee Program",
        "drawSize": "1,717",
        "drawCRS": "688",
        "dd1": "ignored",
    }
    return valid | changes


def _without(field: str) -> dict[str, object]:
    """Build one valid round that lacks `field`."""
    return {key: value for key, value in _round().items() if key != field}


def _payload(*rounds: object) -> bytes:
    """Wrap rounds in the file's top-level object."""
    return json.dumps({"classes": [], "rounds": list(rounds)}).encode()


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


# Real file


def test_parse_draws_fixture_returns_every_round() -> None:
    """All 458 saved rounds parse, starting with the newest."""
    draws = parse_draws(FIXTURE.read_bytes(), SOURCE)

    assert len(draws) == 458
    assert draws[0] == Draw("457", dt.date(2026, 12, 7), "Provincial Nominee Program", 717, 688)


def test_parse_draws_fixture_keeps_lettered_rounds_apart() -> None:
    """Rounds 91a and 91b are two separate draws (SPEC §5.2)."""
    draws = {draw.round: draw for draw in parse_draws(FIXTURE.read_bytes(), SOURCE)}

    assert (draws["91a"].category, draws["91a"].invitations) == ("Federal Skilled Trades", 500)
    assert (draws["91b"].category, draws["91b"].invitations) == ("Provincial Nominee Program", 200)


def test_parse_draws_fixture_parses_thousands_separator() -> None:
    """Round 176 invited "27,332" candidates at a cut-off of 75."""
    draws = {draw.round: draw for draw in parse_draws(FIXTURE.read_bytes(), SOURCE)}

    assert (draws["176"].invitations, draws["176"].crs_cutoff) == (27332, 75)


def test_parse_draws_fixture_output_validates_against_schema(tmp_path: Path) -> None:
    """The real file becomes valid draws.json content."""
    draws = parse_draws(FIXTURE.read_bytes(), SOURCE)
    document = {
        "generated_at": "2026-12-07T12:00:00Z",
        "source_url": SOURCE.url,
        "draws": merge_draws([], draws),
    }

    Storage(tmp_path, SCHEMAS_DIR).validate(DataFile.DRAWS, document)


def test_fetch_downloads_configured_url_and_parses_it() -> None:
    """`fetch` asks the shared client for the source's URL."""
    http = FakeHttp(_payload(_round()))

    draws = fetch(SOURCE, http, dt.datetime(2026, 12, 7, tzinfo=dt.UTC)).draws  # type: ignore[arg-type]

    assert http.urls == ["https://example.com/ee.json"]
    assert [draw.round for draw in draws] == ["457"]


# Accepted variations


def test_parse_draws_numbers_sent_as_json_numbers_are_accepted() -> None:
    """A switch from "717" to 717 doesn't change the meaning, so it doesn't fail the source."""
    [draw] = parse_draws(_payload(_round(drawNumber=457, drawSize=717, drawCRS=688)), SOURCE)

    assert (draw.round, draw.invitations, draw.crs_cutoff) == ("457", 717, 688)


# Malformed payloads


@pytest.mark.parametrize(
    ("content", "message"),
    [
        pytest.param(b"<html>Not found</html>", "is not valid JSON", id="not-json"),
        pytest.param(b"\xff\xfe", "is not valid JSON", id="not-utf-8"),
        pytest.param(b"[]", "no 'rounds' list", id="top-level-list"),
        pytest.param(b'{"classes": []}', "no 'rounds' list", id="missing-rounds"),
        pytest.param(b'{"rounds": {}}', "no 'rounds' list", id="rounds-not-a-list"),
        pytest.param(b'{"rounds": []}', "no 'rounds' list", id="no-rounds"),
    ],
)
def test_parse_draws_malformed_file_raises_parse_error(content: bytes, message: str) -> None:
    """A response without the expected top-level shape fails the source."""
    with pytest.raises(ParseError, match=f"ee_draws: response .*{message}"):
        parse_draws(content, SOURCE)


@pytest.mark.parametrize("field", ["drawNumber", "drawDate", "drawName", "drawSize", "drawCRS"])
def test_parse_draws_missing_field_raises_parse_error(field: str) -> None:
    """Each mapped field is required, so a renamed field is caught at once."""
    with pytest.raises(ParseError, match=f"round #2.*: missing {field}"):
        parse_draws(_payload(_round(drawNumber="458"), _without(field)), SOURCE)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        pytest.param({"drawSize": "5,00"}, "drawSize '5,00' is not a whole number", id="bad-sep"),
        pytest.param({"drawSize": "5.000"}, "drawSize '5.000' is not", id="decimal-point"),
        pytest.param({"drawSize": "-5"}, "drawSize '-5' is not", id="negative"),
        pytest.param({"drawSize": ""}, "drawSize '' is not", id="empty"),
        pytest.param({"drawCRS": "n/a"}, "drawCRS 'n/a' is not", id="crs-text"),
        pytest.param({"drawCRS": 435.5}, "drawCRS 435.5 is not text", id="fraction"),
        pytest.param({"drawCRS": True}, "drawCRS True is not text", id="boolean"),
        pytest.param({"drawCRS": None}, "drawCRS None is not text", id="null"),
        pytest.param({"drawDate": "2026-02-30"}, "is not a YYYY-MM-DD", id="impossible-date"),
        pytest.param({"drawDate": "07/12/2026"}, "is not a YYYY-MM-DD", id="other-date-format"),
        pytest.param({"drawDate": "20261207"}, "is not a YYYY-MM-DD", id="compact-date"),
        pytest.param({"drawNumber": "91A"}, "'91A' is not a round number", id="capital-suffix"),
        pytest.param({"drawNumber": "0"}, "'0' is not a round number", id="round-zero"),
        pytest.param({"drawName": "  "}, "drawName is empty", id="blank-category"),
    ],
)
def test_parse_draws_bad_value_raises_parse_error(changes: dict[str, object], message: str) -> None:
    """One bad value rejects the whole file, so stored draws are never partly replaced."""
    with pytest.raises(ParseError, match=message):
        parse_draws(_payload(_round(), _round(**({"drawNumber": "456"} | changes))), SOURCE)


def test_parse_draws_round_that_is_not_an_object_raises_parse_error() -> None:
    """A round must be a JSON object."""
    with pytest.raises(ParseError, match=r"round #1: is not a JSON object"):
        parse_draws(_payload(["457"]), SOURCE)


def test_parse_draws_repeated_round_raises_parse_error() -> None:
    """Two rounds with one number would overwrite each other when stored."""
    with pytest.raises(ParseError, match="round '457' appears more than once"):
        parse_draws(_payload(_round(), _round(drawSize="500")), SOURCE)


@pytest.mark.parametrize("field", ["drawNumber", "drawSize", "drawCRS"])
def test_parse_draws_huge_number_raises_short_parse_error(field: str) -> None:
    """A 10,000-digit value fails cleanly, and its error text stays short for meta.json."""
    with pytest.raises(ParseError) as caught:
        parse_draws(_payload(_round(**{field: "9" * 10_000})), SOURCE)

    assert len(str(caught.value)) < 200
