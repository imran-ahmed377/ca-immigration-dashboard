"""Tests for loading and validating the source registry."""

from pathlib import Path

import pytest

from tracker.config import (
    Config,
    Jurisdiction,
    SourceConfig,
    SourceType,
    TagRule,
    load_config,
    parse_config,
)
from tracker.errors import ConfigError

REPO_CONFIG = Path(__file__).parents[1] / "config" / "sources.yaml"

VALID_YAML = """
user_agent: "Tracker/1.0"
sources:
  - id: news
    name: News
    type: feed
    jurisdiction: federal
    url: "https://example.com/feed"
    enabled: true
  - id: page
    name: Page
    type: page_watch
    jurisdiction: ontario
    url: "https://example.com/page"
    selector: "#content"
    ignore_selectors: [".banner", "time"]
    enabled: false
tagging:
  pnp: ["provincial nominee", "PNP"]
"""


def _source(**changes: object) -> dict[str, object]:
    """Build a valid feed entry with some fields changed or added."""
    valid: dict[str, object] = {
        "id": "news",
        "name": "News",
        "type": "feed",
        "jurisdiction": "federal",
        "url": "https://example.com/feed",
        "enabled": True,
    }
    return valid | changes


def _oinp_source(**changes: object) -> dict[str, object]:
    """Build a valid oinp_draws entry with some fields changed or added."""
    valid = _source(
        id="oinp",
        type="oinp_draws",
        jurisdiction="ontario",
        url="https://example.com/{year}-updates",
        first_year=2025,
    )
    return valid | changes


def _config(*sources: object, **changes: object) -> dict[str, object]:
    """Build a valid registry around `sources`, with some top-level fields changed or added."""
    valid: dict[str, object] = {
        "user_agent": "Tracker/1.0",
        "sources": list(sources) or [_source()],
        "tagging": {"pnp": ["PNP"]},
    }
    return valid | changes


def _without(data: dict[str, object], key: str) -> dict[str, object]:
    """Copy `data`, leaving out `key`."""
    return {name: value for name, value in data.items() if name != key}


def test_load_config_valid_file_returns_every_field(tmp_path: Path) -> None:
    """A valid file becomes typed dataclasses in the same order as the file."""
    path = tmp_path / "sources.yaml"
    path.write_text(VALID_YAML, encoding="utf-8")

    config = load_config(path)

    assert config == Config(
        user_agent="Tracker/1.0",
        sources=(
            SourceConfig(
                id="news",
                name="News",
                type=SourceType.FEED,
                jurisdiction=Jurisdiction.FEDERAL,
                url="https://example.com/feed",
                enabled=True,
            ),
            SourceConfig(
                id="page",
                name="Page",
                type=SourceType.PAGE_WATCH,
                jurisdiction=Jurisdiction.ONTARIO,
                url="https://example.com/page",
                enabled=False,
                selector="#content",
                ignore_selectors=(".banner", "time"),
            ),
        ),
        tagging=(TagRule(tag="pnp", keywords=("provincial nominee", "PNP")),),
    )


def test_load_config_repo_registry_is_valid() -> None:
    """The registry committed to the repo loads, so a bad edit to it fails CI."""
    config = load_config(REPO_CONFIG)

    assert config.sources
    assert config.tagging


def test_parse_config_page_watch_without_selectors_uses_defaults() -> None:
    """A page watch covers the whole `main` element unless told otherwise (SPEC F3)."""
    config = parse_config(_config(_source(type="page_watch")))

    assert config.sources[0].selector == "main"
    assert config.sources[0].ignore_selectors == ()


def test_parse_config_disabled_source_accepts_placeholder_url() -> None:
    """A source can be registered before its URL is confirmed, as long as it stays disabled."""
    config = parse_config(_config(_source(url="TODO: confirm", enabled=False)))

    assert config.sources[0].url == "TODO: confirm"


@pytest.mark.parametrize(
    ("content", "message"),
    [
        pytest.param(None, "Cannot read config file", id="missing-file"),
        pytest.param(b"sources: [unclosed", "Cannot read config file", id="malformed-yaml"),
        pytest.param(b"user_agent: \xff\xfe", "Cannot read config file", id="not-utf-8"),
        pytest.param(b"user_agent: 2026-13-01", "Cannot read config file", id="impossible-date"),
        pytest.param(b"", "config: must be a mapping", id="empty-file"),
    ],
)
def test_load_config_unusable_file_raises_config_error(
    tmp_path: Path, content: bytes | None, message: str
) -> None:
    """File-level problems surface as `ConfigError`, not as OS or YAML exceptions."""
    path = tmp_path / "sources.yaml"
    if content is not None:
        path.write_bytes(content)

    with pytest.raises(ConfigError, match=message):
        load_config(path)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        pytest.param(_without(_config(), "user_agent"), "missing user_agent", id="no-user-agent"),
        pytest.param(_config(user_agent=" "), "user_agent: must be non-empty", id="blank-agent"),
        pytest.param(_config(source=[]), "config: unknown source", id="unknown-top-level-key"),
        pytest.param(_config(sources=[]), "sources: must be a list", id="no-sources"),
        pytest.param(_config(tagging=["pnp"]), "tagging: must be a mapping", id="tagging-list"),
        pytest.param(_config(tagging={"pnp": []}), "at least one keyword", id="tag-no-keywords"),
        pytest.param(_config(tagging={"pnp": [False]}), "'pnp': must be", id="keyword-not-text"),
    ],
)
def test_parse_config_invalid_top_level_raises_config_error(data: object, message: str) -> None:
    """Each broken rule outside the source entries is rejected with a message naming it."""
    with pytest.raises(ConfigError, match=message):
        parse_config(data)


@pytest.mark.parametrize(
    ("source", "message"),
    [
        pytest.param("news", "source #1: must be a mapping", id="not-a-mapping"),
        pytest.param(_without(_source(), "url"), "source #1: missing url", id="missing-field"),
        pytest.param(_source(enable=True), "source #1: unknown enable", id="unknown-field"),
        pytest.param(_source(id=7), "source #1: id: must be non-empty text", id="id-not-text"),
        pytest.param(_source(type="rss"), "'news': type: must be one of", id="unknown-type"),
        pytest.param(
            _source(jurisdiction="mars"), "jurisdiction: must be one of", id="unknown-jurisdiction"
        ),
        pytest.param(_source(enabled="false"), "enabled: must be true or false", id="text-bool"),
        pytest.param(_source(url="TODO: confirm"), "full http", id="enabled-placeholder-url"),
        pytest.param(_source(url="ftp://example.com/x"), "full http", id="unsupported-scheme"),
        pytest.param(_source(url="https://["), "full http", id="malformed-host"),
        pytest.param(_source(selector="main"), "only page_watch", id="selector-on-feed"),
        pytest.param(
            _source(type="ee_draws", ignore_selectors=[]), "only page_watch", id="ignore-on-draws"
        ),
        pytest.param(
            _source(type="page_watch", selector=""), "selector: must be non-empty", id="no-selector"
        ),
        pytest.param(
            _source(type="page_watch", ignore_selectors=".x"), "must be a list", id="ignore-as-text"
        ),
        pytest.param(_source(first_year=2025), "only oinp_draws", id="first-year-on-feed"),
        pytest.param(_source(history="h.json"), "only oinp_draws", id="history-on-feed"),
        pytest.param(_oinp_source(history=""), "history: must be non-empty", id="blank-history"),
        pytest.param(_oinp_source(history=["h.json"]), "history: must be", id="history-as-list"),
        pytest.param(_oinp_source(selector="main"), "only page_watch", id="selector-on-oinp"),
        pytest.param(_without(_oinp_source(), "first_year"), "missing first_year", id="no-year"),
        pytest.param(_oinp_source(first_year="2025"), "first_year must be", id="year-as-text"),
        pytest.param(_oinp_source(first_year=True), "first_year must be", id="year-as-bool"),
        pytest.param(_oinp_source(first_year=225), "first_year must be", id="year-typo"),
        pytest.param(
            _oinp_source(url="https://example.com/updates"),
            "{year} exactly once",
            id="no-year-slot",
        ),
        pytest.param(
            _oinp_source(url="https://example.com/{year}/{year}"),
            "{year} exactly once",
            id="two-year-slots",
        ),
    ],
)
def test_parse_config_invalid_source_raises_config_error(source: object, message: str) -> None:
    """Each broken source rule is rejected with a message naming the source and field."""
    with pytest.raises(ConfigError, match=message):
        parse_config(_config(source))


def test_parse_config_oinp_draws_source_keeps_its_first_year() -> None:
    """An oinp_draws source reads its yearly pages from `first_year` on (SPEC F5)."""
    config = parse_config(_config(_oinp_source()))

    assert config.sources[0].type is SourceType.OINP_DRAWS
    assert config.sources[0].first_year == 2025
    assert config.sources[0].url == "https://example.com/{year}-updates"
    assert config.sources[0].history is None


def test_parse_config_oinp_draws_source_keeps_its_history_path() -> None:
    """The draws before `first_year` come from the file `history` names (SPEC F5)."""
    config = parse_config(_config(_oinp_source(history="config/oinp_history.json")))

    assert config.sources[0].history == "config/oinp_history.json"


def test_parse_config_disabled_oinp_draws_source_accepts_placeholder_url() -> None:
    """Like any source, a disabled oinp_draws source can wait for its URL."""
    config = parse_config(_config(_oinp_source(url="TODO: confirm", enabled=False)))

    assert config.sources[0].url == "TODO: confirm"


def test_parse_config_second_oinp_draws_source_raises_config_error() -> None:
    """Each oinp_draws run replaces the stored OINP draws, so two sources would clash."""
    second = _oinp_source(id="oinp2")

    with pytest.raises(ConfigError, match="only one oinp_draws source is allowed, found oinp"):
        parse_config(_config(_oinp_source(), second))


def test_parse_config_duplicate_source_id_raises_config_error() -> None:
    """Two sources can't share an ID, even if everything else about them differs."""
    duplicate = _source(name="Other", url="https://example.com/other")

    with pytest.raises(ConfigError, match="'news': id is used more than once"):
        parse_config(_config(_source(), duplicate))
