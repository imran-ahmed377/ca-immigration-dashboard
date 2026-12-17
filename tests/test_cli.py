"""Tests for the command line, run in a temporary copy of the project's config and schemas."""

import datetime as dt
import json
import logging
import runpy
import shutil
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

import tracker.__main__ as cli
from tracker.config import YEAR_PLACEHOLDER, SourceType, load_config
from tracker.errors import FetchError

REPO = Path(__file__).parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
CONFIG = load_config(REPO / "config" / "sources.yaml")
NOW = dt.datetime(2026, 12, 7, 12, 0, tzinfo=dt.UTC)
# NOW falls in 2026, so the oinp_draws source reads the pages of 2025 and 2026.
OINP_YEARS = (2025, 2026)


def _saved_responses() -> dict[str, bytes | Exception]:
    """Return the saved response for every URL the configured sources request at NOW.

    The oinp_updates page watch reads the 2026 OINP page too, and gets the same response.
    """
    responses: dict[str, bytes | Exception] = {
        source.url: next(FIXTURES.glob(f"{source.id}.*")).read_bytes()
        for source in CONFIG.sources
        if source.type is not SourceType.OINP_DRAWS
    }
    for source in CONFIG.sources:
        if source.type is SourceType.OINP_DRAWS:
            for year in OINP_YEARS:
                url = source.url.replace(YEAR_PLACEHOLDER, str(year))
                responses[url] = (FIXTURES / f"oinp_draws_{year}.html").read_bytes()
    return responses


# The saved response for each URL the configured sources request.
RESPONSES = _saved_responses()


class FakeHttp:
    """Stand-in for `HttpClient` that serves saved responses and records requested URLs."""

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


@pytest.fixture
def workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Run from a temporary folder holding copies of the config and schemas."""
    shutil.copytree(REPO / "config", tmp_path / "config")
    shutil.copytree(REPO / "schemas", tmp_path / "schemas")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(cli.RUN_ID_VARIABLE, raising=False)
    return tmp_path


@pytest.fixture
def http(monkeypatch: pytest.MonkeyPatch) -> FakeHttp:
    """Make the CLI use a fake client that serves the saved responses."""
    fake = FakeHttp(RESPONSES)
    monkeypatch.setattr(cli, "HttpClient", lambda user_agent: fake)
    return fake


def _meta(workdir: Path) -> dict[str, object]:
    """Read the written meta.json."""
    return json.loads((workdir / "site" / "data" / "meta.json").read_text(encoding="utf-8"))


def _statuses(workdir: Path) -> dict[str, str]:
    """Return each source's status from the written meta.json."""
    return {source["id"]: source["status"] for source in _meta(workdir)["sources"]}


# Exit code 0


def test_main_full_run_writes_every_file_and_returns_0(workdir: Path, http: FakeHttp) -> None:
    """With no options, every source runs and all five files are written."""
    assert cli.main([], now=NOW) == 0

    written = sorted(path.name for path in (workdir / "site" / "data").iterdir())
    assert written == ["draws.json", "meta.json", "news.json", "oinp_draws.json", "watches.json"]
    assert set(_statuses(workdir).values()) == {"ok"}


def test_main_one_failing_source_still_returns_0(workdir: Path, http: FakeHttp) -> None:
    """One success is enough for exit code 0 (SPEC P8)."""
    http.responses = RESPONSES | {CONFIG.sources[0].url: FetchError("down")}

    assert cli.main([], now=NOW) == 0
    assert _statuses(workdir)[CONFIG.sources[0].id] == "error"


def test_main_source_option_runs_only_those_sources(workdir: Path, http: FakeHttp) -> None:
    """`--source` can repeat, and every other source is skipped without a request."""
    exit_code = cli.main(["--source", "ee_draws", "--source", "oinp_main"], now=NOW)

    assert exit_code == 0
    statuses = _statuses(workdir)
    assert {i for i, status in statuses.items() if status == "ok"} == {"ee_draws", "oinp_main"}
    assert {status for i, status in statuses.items() if i not in {"ee_draws", "oinp_main"}} == {
        "skipped"
    }
    assert len(http.urls) == 2


def test_main_dry_run_fetches_but_writes_nothing(workdir: Path, http: FakeHttp) -> None:
    """`--dry-run` does everything except write, so not even the data folder appears."""
    assert cli.main(["--dry-run"], now=NOW) == 0

    assert set(http.urls) == set(RESPONSES)
    assert not (workdir / "site").exists()


def test_main_run_id_comes_from_github_actions(
    workdir: Path, http: FakeHttp, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On GitHub the run ID is recorded, and locally the run is called "local"."""
    cli.main([], now=NOW)
    assert _meta(workdir)["run_id"] == "local"

    monkeypatch.setenv(cli.RUN_ID_VARIABLE, "123456")
    cli.main([], now=NOW)
    assert _meta(workdir)["run_id"] == "123456"


def test_main_log_level_option_sets_level(workdir: Path, http: FakeHttp) -> None:
    """`--log-level` controls how much the pipeline reports."""
    cli.main(["--log-level", "WARNING"], now=NOW)

    assert logging.getLogger().level == logging.WARNING


# Exit code 1


def test_main_every_source_failing_returns_1(workdir: Path, http: FakeHttp) -> None:
    """With no success at all, the run fails, though meta.json still records why."""
    http.responses = {url: FetchError("down") for url in RESPONSES}

    assert cli.main([], now=NOW) == 1
    assert set(_statuses(workdir).values()) == {"error"}


def test_main_only_disabled_sources_selected_returns_1(workdir: Path, http: FakeHttp) -> None:
    """Selecting only a disabled source means nothing ran, which is not a success."""
    config = workdir / "config" / "sources.yaml"
    text = config.read_text(encoding="utf-8")
    start = text.index("  - id: oinp_main")
    end = text.index("enabled: true", start)
    config.write_text(text[:end] + "enabled: false" + text[end + 13 :], encoding="utf-8")

    assert cli.main(["--source", "oinp_main"], now=NOW) == 1
    assert http.urls == []


def test_main_corrupt_stored_file_returns_1_and_writes_nothing(
    workdir: Path, http: FakeHttp
) -> None:
    """A validation failure stops the run before any file changes (SPEC P5)."""
    data = workdir / "site" / "data"
    data.mkdir(parents=True)
    (data / "news.json").write_text('{"items": "broken"}', encoding="utf-8")

    assert cli.main([], now=NOW) == 1
    assert [path.name for path in data.iterdir()] == ["news.json"]


# Exit code 2


@pytest.mark.parametrize(
    "argv",
    [["--bogus"], ["--log-level", "LOUD"], ["--source"], ["extra"]],
    ids=["unknown-option", "bad-level", "missing-id", "positional"],
)
def test_main_bad_usage_exits_2(workdir: Path, http: FakeHttp, argv: list[str]) -> None:
    """Malformed command lines are rejected with exit code 2."""
    with pytest.raises(SystemExit) as caught:
        cli.main(argv, now=NOW)

    assert caught.value.code == 2


def test_main_unknown_source_returns_2(
    workdir: Path, http: FakeHttp, caplog: pytest.LogCaptureFixture
) -> None:
    """A typo in `--source` is reported with the valid IDs, before anything is fetched."""
    with caplog.at_level(logging.ERROR):
        assert cli.main(["--source", "ee-draws"], now=NOW) == 2

    assert "Unknown --source: ee-draws" in caplog.text
    assert "ee_draws" in caplog.text
    assert http.urls == []


@pytest.mark.parametrize(
    "content", [None, "sources: [", "user_agent: x\nsources: []\ntagging: {}\n"]
)
def test_main_invalid_config_returns_2(workdir: Path, http: FakeHttp, content: str | None) -> None:
    """A missing, unreadable, or invalid config stops the run with exit code 2."""
    config = workdir / "config" / "sources.yaml"
    if content is None:
        config.unlink()
    else:
        config.write_text(content, encoding="utf-8")

    assert cli.main([], now=NOW) == 2
    assert http.urls == []


# Entry point


def test_module_entry_point_runs_main(
    workdir: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`python -m tracker` calls `main`, here asking only for help."""
    monkeypatch.setattr(sys, "argv", ["tracker", "--help"])
    # runpy warns if the module it is about to run was already imported by another test.
    monkeypatch.delitem(sys.modules, "tracker.__main__")

    with pytest.raises(SystemExit) as caught:
        runpy.run_module("tracker", run_name="__main__")

    assert caught.value.code == 0
    assert "--dry-run" in capsys.readouterr().out
