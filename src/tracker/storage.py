"""Load, merge, validate, and atomically write the JSON files in `site/data/`."""

import datetime as dt
import json
import string
from collections.abc import Iterable, Mapping
from enum import StrEnum
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

from tracker.errors import ValidationError
from tracker.models import Draw, NewsItem, OinpDraw, PageWatch, format_timestamp

# Retention limits from SPEC P3.
NEWS_MAX_AGE = dt.timedelta(days=365)
NEWS_MAX_ITEMS = 1000

# A JSON object. Any is safe here because every object is checked against its schema when it
# is loaded and again before it is written.
type JsonObject = dict[str, Any]


class DataFile(StrEnum):
    """The files in `site/data/`, each with a schema of the same name."""

    NEWS = "news"
    DRAWS = "draws"
    WATCHES = "watches"
    OINP_DRAWS = "oinp_draws"
    META = "meta"


class Storage:
    """Reads and writes data files, checking each one against its JSON Schema."""

    def __init__(self, data_dir: Path, schemas_dir: Path) -> None:
        """Use `data_dir` for the data files and `schemas_dir` for their schemas."""
        self._data_dir = data_dir
        self._schemas_dir = schemas_dir

    def load(self, file: DataFile) -> JsonObject | None:
        """Read a data file, or return `None` if it doesn't exist yet.

        Raises:
            ValidationError: If the file is corrupt. Treating it as missing would replace the
                stored history with an empty start.
        """
        path = self._path(file)
        try:
            document: JsonObject = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except ValueError as err:
            raise ValidationError(f"{path.name} is not valid JSON: {err}") from err
        self.validate(file, document)
        return document

    def validate(self, file: DataFile, document: JsonObject) -> None:
        """Check a document against its schema.

        Raises:
            ValidationError: If it doesn't match, naming the most relevant problem.
        """
        schema_path = self._schemas_dir / f"{file}.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        error = best_match(Draft202012Validator(schema).iter_errors(document))
        if error is not None:
            raise ValidationError(f"{file}.json is invalid at {error.json_path}: {error.message}")

    def validate_all(self, documents: Mapping[DataFile, JsonObject]) -> None:
        """Check every document against its schema, without writing anything.

        Raises:
            ValidationError: For the first invalid document.
        """
        for file, document in documents.items():
            self.validate(file, document)

    def write_all(self, documents: Mapping[DataFile, JsonObject]) -> None:
        """Validate every document, then write them all.

        Raises:
            ValidationError: If any document is invalid. Nothing is written in that case.
        """
        # Finish everything that can reject the data before touching the first file.
        self.validate_all(documents)
        contents = {self._path(file): _encode(document) for file, document in documents.items()}

        self._data_dir.mkdir(parents=True, exist_ok=True)
        for path, content in contents.items():
            _write_atomically(path, content)

    def _path(self, file: DataFile) -> Path:
        """Return where a data file lives."""
        return self._data_dir / f"{file}.json"


def build_document(body: JsonObject, previous: JsonObject | None, now: dt.datetime) -> JsonObject:
    """Add `generated_at` to a file's content.

    If nothing else changed since `previous`, its time is kept, so an unchanged file stays
    byte-identical. Pass `None` as `previous` to always use `now`.
    """
    if previous is not None:
        unchanged = {**body, "generated_at": previous["generated_at"]}
        if unchanged == previous:
            return unchanged
    return {**body, "generated_at": format_timestamp(now)}


def merge_news(
    stored: Iterable[JsonObject], fetched: Iterable[NewsItem], now: dt.datetime
) -> list[JsonObject]:
    """Add fetched news to stored news, then sort it and drop what is too old (SPEC P2, P3).

    The first record seen for an ID is kept. A later duplicate only adds its tags.
    """
    merged = {record["id"]: record for record in stored}
    for item in fetched:
        record = item.to_dict()
        known = merged.get(item.id)
        if known is None:
            merged[item.id] = record
        else:
            # Append only missing tags, so fetching the same item again changes nothing.
            new_tags = [tag for tag in item.tags if tag not in known["tags"]]
            merged[item.id] = {**known, "tags": known["tags"] + new_tags}

    # Timestamps share one fixed-width UTC format, so comparing them as text is correct.
    oldest_kept = format_timestamp(now - NEWS_MAX_AGE)
    recent = [record for record in merged.values() if record["published_at"] >= oldest_kept]

    # Two stable sorts give newest first, with ties in ascending ID order (SPEC §5.1).
    recent.sort(key=lambda record: str(record["id"]))
    recent.sort(key=lambda record: str(record["published_at"]), reverse=True)
    return recent[:NEWS_MAX_ITEMS]


def merge_draws(stored: Iterable[JsonObject], fetched: Iterable[Draw]) -> list[JsonObject]:
    """Combine draws by round, newest round first. Fetched values win (SPEC P2)."""
    merged = {record["round"]: record for record in stored}
    merged.update({draw.round: draw.to_dict() for draw in fetched})
    return [merged[number] for number in sorted(merged, key=_round_order, reverse=True)]


def sort_oinp_draws(fetched: Iterable[OinpDraw]) -> list[JsonObject]:
    """Return OINP draws newest first, with draws on the same day in ID order (SPEC §5.5).

    There is no merge: the yearly pages hold the whole history, and Ontario sometimes edits
    an announcement, so a successful run replaces the stored draws.
    """
    records = [draw.to_dict() for draw in fetched]
    # Two stable sorts give newest first, with ties in ascending ID order.
    records.sort(key=lambda record: str(record["id"]))
    records.sort(key=lambda record: str(record["date"]), reverse=True)
    return records


def merge_pages(stored: Iterable[JsonObject], fetched: Iterable[PageWatch]) -> list[JsonObject]:
    """Update watched pages and work out which ones changed (SPEC F3), sorted by ID.

    Pages that weren't fetched in this run keep their stored record (SPEC P4).
    """
    merged = {record["id"]: record for record in stored}
    for page in fetched:
        record = page.to_dict()
        known = merged.get(page.id)
        # A page seen for the first time is a baseline, which doesn't count as a change.
        changed = known is not None and known["content_hash"] != page.content_hash
        record["changed_in_last_run"] = changed
        if changed:
            record["last_changed_at"] = record["last_checked_at"]
        else:
            record["last_changed_at"] = known["last_changed_at"] if known else None
        merged[page.id] = record
    return [merged[page_id] for page_id in sorted(merged)]


def _round_order(number: str) -> tuple[int, str]:
    """Sort rounds by their number, then by letter suffix, so that "100" follows "99"."""
    digits = number.rstrip(string.ascii_lowercase)
    return int(digits), number[len(digits) :]


def _encode(document: JsonObject) -> bytes:
    """Serialize a document so that equal content always gives equal bytes (SPEC P6)."""
    text = json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True)
    return f"{text}\n".encode()


def _write_atomically(path: Path, content: bytes) -> None:
    """Replace `path` in one step, so readers never see a half-written file."""
    # The temporary file must be in the same folder, because a rename is only atomic within
    # one filesystem.
    temporary = path.with_name(f"{path.name}.tmp")
    try:
        temporary.write_bytes(content)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
