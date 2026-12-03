---
paths:
  - "src/**/*.py"
  - "tests/**/*.py"
---
# Python rules

Ruff and mypy enforce the rules marked (checked). The rest are up to the author and reviewer.

## Style
- Start every file with a module docstring that explains its purpose (checked).
- Give every function and class a Google-style docstring (checked). Add `Args`, `Returns`, and `Raises` sections when the signature doesn't make them obvious.
- Put type hints on every function, including tests (checked). Use `Any` only with a `# noqa: ANN401` and a comment saying why.
- Put a short comment before each logical block that explains what it does and why. Don't narrate obvious lines.
- Use named constants instead of magic numbers. Ruff checks only comparisons, and only in `src/`.
- Leave no commented-out code or unused imports (checked).
- Keep functions under about 40 lines. Split them when they grow.

## Design
- Keep parsers pure: they take strings or bytes and return models. Only `http.py`, `storage.py`, and `config.py` do I/O.
- Respect the "Does NOT" column of the module table in `docs/ARCHITECTURE.md`.
- Use frozen dataclasses for models and config.
- Send every HTTP request through `tracker.http`, so the User-Agent, timeout, retry, and rate-limit rules always apply.
- Store times as UTC, formatted as ISO 8601 with a `Z` suffix (SPEC §5).

## Errors and logging
- Raise the specific exception from `errors.py`, and chain the cause with `raise ... from err`.
- Catch broad exceptions only at the per-source boundary in `pipeline.py`. Never use a bare `except:`.
- Log with `logging.getLogger(__name__)`, never `print` (checked). Pass values as arguments: `logger.info("Fetched %s", source_id)`.

## Tests
- Never touch the network. Use the saved responses in `tests/fixtures/`.
- Test one behaviour per test, laid out as Arrange / Act / Assert.
- Name tests `test_<unit>_<condition>_<expected>`.
- Write files only under pytest's `tmp_path`, never in the real `site/data/`.
- Change code and its tests in the same commit.
