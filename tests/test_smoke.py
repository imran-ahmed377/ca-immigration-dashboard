"""Smoke test that the installed package is complete and importable."""

import importlib
import pkgutil

import tracker

EXPECTED_MODULES = {
    "tracker.__main__",
    "tracker.config",
    "tracker.errors",
    "tracker.http",
    "tracker.models",
    "tracker.pipeline",
    "tracker.sources",
    "tracker.sources.base",
    "tracker.sources.ee_draws",
    "tracker.sources.feed",
    "tracker.sources.page_watch",
    "tracker.storage",
    "tracker.tagging",
}


def test_package_all_modules_import_with_docstrings() -> None:
    """Every module in ARCHITECTURE.md exists, imports, and has a header docstring."""
    # Arrange: discover modules from the installed package rather than from file paths.
    found = {info.name for info in pkgutil.walk_packages(tracker.__path__, prefix="tracker.")}

    # Act
    undocumented = [name for name in sorted(found) if not importlib.import_module(name).__doc__]

    # Assert: later tasks may add modules, so only missing ones are a failure.
    assert found >= EXPECTED_MODULES
    assert undocumented == []
