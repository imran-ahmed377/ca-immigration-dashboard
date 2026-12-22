"""Load and validate `config/sources.yaml` into frozen dataclasses."""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from tracker.errors import ConfigError

DEFAULT_SELECTOR = "main"
# Where an oinp_draws URL takes the year of each yearly page.
YEAR_PLACEHOLDER = "{year}"
# The range of years an oinp_draws source may start from, to catch typos such as 225.
_FIRST_YEARS = range(2000, 2101)

_CONFIG_KEYS = frozenset({"user_agent", "sources", "tagging"})
_SOURCE_KEYS = frozenset({"id", "name", "type", "jurisdiction", "url", "enabled"})
_PAGE_WATCH_KEYS = frozenset({"selector", "ignore_selectors"})
_OINP_DRAWS_KEYS = frozenset({"first_year", "history"})
_WEB_SCHEMES = frozenset({"http", "https"})


class SourceType(StrEnum):
    """Kinds of source the pipeline can fetch, one per module in `tracker.sources`."""

    FEED = "feed"
    EE_DRAWS = "ee_draws"
    PAGE_WATCH = "page_watch"
    OINP_DRAWS = "oinp_draws"


class Jurisdiction(StrEnum):
    """Governments whose updates are tracked (SPEC §5.1)."""

    FEDERAL = "federal"
    ONTARIO = "ontario"


@dataclass(frozen=True)
class SourceConfig:
    """One entry in the source registry.

    `selector` and `ignore_selectors` are CSS selectors that only page watches use.
    `first_year` is the first yearly page an `oinp_draws` source reads; its `url` holds
    `{year}` where each page's year goes. `history`, if set, is the path of a JSON file with
    that source's draws from before `first_year`, relative to the repository root.
    """

    id: str
    name: str
    type: SourceType
    jurisdiction: Jurisdiction
    url: str
    enabled: bool
    selector: str = DEFAULT_SELECTOR
    ignore_selectors: tuple[str, ...] = ()
    first_year: int | None = None
    history: str | None = None


@dataclass(frozen=True)
class TagRule:
    """A tag and the keywords that assign it to a news item."""

    tag: str
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class Config:
    """The whole registry: request identity, sources, and tagging rules, in file order."""

    user_agent: str
    sources: tuple[SourceConfig, ...]
    tagging: tuple[TagRule, ...]


def load_config(path: Path) -> Config:
    """Read and validate the registry file.

    Raises:
        ConfigError: If the file can't be read, isn't valid YAML, or breaks a rule.
    """
    # ValueError covers text that isn't UTF-8 and impossible YAML dates such as 2026-13-01.
    try:
        data: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError) as err:
        raise ConfigError(f"Cannot read config file {path}: {err}") from err
    return parse_config(data)


def parse_config(data: object) -> Config:
    """Validate already-loaded YAML data and convert it to a `Config`.

    Raises:
        ConfigError: On the first rule broken, naming the source and field at fault.
    """
    raw = _require_mapping(data, "config")
    _check_keys(raw, "config", required=_CONFIG_KEYS)
    return Config(
        user_agent=_require_text(raw["user_agent"], "user_agent"),
        sources=_parse_sources(raw["sources"]),
        tagging=_parse_tagging(raw["tagging"]),
    )


def _parse_sources(data: object) -> tuple[SourceConfig, ...]:
    """Parse the source list and check that no ID is used twice."""
    entries = _require_list(data, "sources")
    sources = tuple(_parse_source(entry, number) for number, entry in enumerate(entries, start=1))

    # IDs link stored records and statuses to their source, so a duplicate would mix up data.
    seen: set[str] = set()
    for source in sources:
        if source.id in seen:
            raise ConfigError(f"source '{source.id}': id is used more than once")
        seen.add(source.id)

    # Each successful oinp_draws run replaces every stored OINP draw, so a second source of
    # that type would erase the first one's draws.
    oinp = [source.id for source in sources if source.type is SourceType.OINP_DRAWS]
    if len(oinp) > 1:
        raise ConfigError(f"only one oinp_draws source is allowed, found {_join(oinp)}")
    return sources


def _parse_source(data: object, number: int) -> SourceConfig:
    """Parse one source. `number` identifies it in errors until its ID is known."""
    raw = _require_mapping(data, f"source #{number}")
    optional = _PAGE_WATCH_KEYS | _OINP_DRAWS_KEYS
    _check_keys(raw, f"source #{number}", required=_SOURCE_KEYS, optional=optional)
    source_id = _require_text(raw["id"], f"source #{number}: id")
    where = f"source '{source_id}'"

    # Keys meant for another type would be silently ignored, so treat them as a mistake.
    source_type = _require_choice(raw["type"], SourceType, f"{where}: type")
    for owner, keys in (
        (SourceType.PAGE_WATCH, _PAGE_WATCH_KEYS),
        (SourceType.OINP_DRAWS, _OINP_DRAWS_KEYS),
    ):
        misplaced = keys.intersection(raw)
        if misplaced and source_type is not owner:
            raise ConfigError(f"{where}: only {owner} sources can have {_join(misplaced)}")

    # A disabled source may hold a placeholder URL until the real one is confirmed.
    enabled = _require_bool(raw["enabled"], f"{where}: enabled")
    url = _require_text(raw["url"], f"{where}: url")
    if enabled and not is_web_url(url):
        raise ConfigError(f"{where}: url must be a full http(s) URL when enabled, got {url!r}")

    return SourceConfig(
        id=source_id,
        name=_require_text(raw["name"], f"{where}: name"),
        type=source_type,
        jurisdiction=_require_choice(raw["jurisdiction"], Jurisdiction, f"{where}: jurisdiction"),
        url=url,
        enabled=enabled,
        selector=_require_text(raw.get("selector", DEFAULT_SELECTOR), f"{where}: selector"),
        ignore_selectors=_require_texts(
            raw.get("ignore_selectors", []), f"{where}: ignore_selectors"
        ),
        first_year=_oinp_first_year(raw, source_type, url, where),
        history=_optional_text(raw, "history", where),
    )


def _oinp_first_year(
    raw: dict[str, object], source_type: SourceType, url: str, where: str
) -> int | None:
    """Return an oinp_draws source's first year, after checking its URL has `{year}` once.

    A disabled source's placeholder URL, which isn't a web address, needs no `{year}`.
    """
    if source_type is not SourceType.OINP_DRAWS:
        return None
    if is_web_url(url) and url.count(YEAR_PLACEHOLDER) != 1:
        raise ConfigError(f"{where}: url must contain {YEAR_PLACEHOLDER} exactly once")
    if "first_year" not in raw:
        raise ConfigError(f"{where}: missing first_year")
    year = raw["first_year"]
    # bool is a kind of int in Python, so rule it out by name.
    if isinstance(year, bool) or not isinstance(year, int) or year not in _FIRST_YEARS:
        raise ConfigError(f"{where}: first_year must be a year such as 2025, got {year!r}")
    return year


def _optional_text(raw: dict[str, object], key: str, where: str) -> str | None:
    """Return an optional text field, or `None` when the source leaves it out."""
    if key not in raw:
        return None
    return _require_text(raw[key], f"{where}: {key}")


def _parse_tagging(data: object) -> tuple[TagRule, ...]:
    """Parse the tag-to-keywords mapping, keeping the file's order."""
    rules = []
    for tag, keywords in _require_mapping(data, "tagging").items():
        where = f"tagging '{tag}'"
        rule = TagRule(tag=_require_text(tag, where), keywords=_require_texts(keywords, where))
        # A tag with no keywords could never be assigned.
        if not rule.keywords:
            raise ConfigError(f"{where}: needs at least one keyword")
        rules.append(rule)
    return tuple(rules)


def is_web_url(url: str) -> bool:
    """Return whether `url` is absolute, with an http(s) scheme and a host."""
    # urlsplit raises ValueError on malformed hosts such as "https://[".
    try:
        parts = urlsplit(url)
        return parts.scheme in _WEB_SCHEMES and bool(parts.hostname)
    except ValueError:
        return False


def _check_keys(
    raw: dict[str, object],
    where: str,
    *,
    required: frozenset[str],
    optional: frozenset[str] = frozenset(),
) -> None:
    """Reject missing keys, and unknown keys because they are usually typos."""
    if missing := required.difference(raw):
        raise ConfigError(f"{where}: missing {_join(missing)}")
    if unknown := set(raw).difference(required, optional):
        raise ConfigError(f"{where}: unknown {_join(unknown)}")


def _require_mapping(value: object, where: str) -> dict[str, object]:
    """Return `value` if it is a mapping with only text keys."""
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ConfigError(f"{where}: must be a mapping with text keys")
    return value


def _require_list(value: object, where: str) -> list[object]:
    """Return `value` if it is a list with at least one entry."""
    if not isinstance(value, list) or not value:
        raise ConfigError(f"{where}: must be a list with at least one entry")
    return value


def _require_text(value: object, where: str) -> str:
    """Return `value` if it is text that isn't blank."""
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where}: must be non-empty text, got {value!r}")
    return value


def _require_texts(value: object, where: str) -> tuple[str, ...]:
    """Return `value` as a tuple if it is a list, possibly empty, of non-blank text."""
    if not isinstance(value, list):
        raise ConfigError(f"{where}: must be a list, got {value!r}")
    return tuple(_require_text(entry, where) for entry in value)


def _require_bool(value: object, where: str) -> bool:
    """Return `value` if it is a real boolean, not text such as "false"."""
    if not isinstance(value, bool):
        raise ConfigError(f"{where}: must be true or false, got {value!r}")
    return value


def _require_choice[ChoiceT: StrEnum](value: object, choices: type[ChoiceT], where: str) -> ChoiceT:
    """Return the member of `choices` whose value is `value`."""
    text = _require_text(value, where)
    try:
        return choices(text)
    except ValueError as err:
        raise ConfigError(f"{where}: must be one of {_join(choices)}, got {text!r}") from err


def _join(names: Iterable[str]) -> str:
    """Format names for an error message in a stable order."""
    return ", ".join(sorted(names))
