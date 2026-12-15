"""Runs the JavaScript unit tests in `tests/js/` with Node's built-in test runner.

Node is optional on a developer's machine, and without Node 22 or later these tests are
skipped. CI installs Node and sets the `CI` variable, and there a missing Node fails the
test instead, so the JavaScript tests can never be skipped silently.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
JS_TESTS = sorted((REPO_ROOT / "tests" / "js").glob("*.test.mjs"))
# Node 22 loads site/assets/*.js as ES modules without a package.json saying so.
MIN_NODE_MAJOR = 22
TIMEOUT_SECONDS = 60
# West of UTC, so a date formatted in the wrong time zone shows the day before.
TEST_TIME_ZONE = "America/Vancouver"


def _node_major(node: str) -> int | None:
    """Return the major version of the Node binary at `node`, or None if unreadable."""
    result = subprocess.run(
        [node, "--version"], capture_output=True, text=True, timeout=TIMEOUT_SECONDS, check=False
    )
    match = re.fullmatch(r"v(\d+)\.\d+\.\d+\s*", result.stdout)
    return int(match[1]) if match else None


def _require_node() -> str:
    """Return the path to Node, or skip (fail in CI) when a recent Node isn't installed."""
    node = shutil.which("node")
    major = _node_major(node) if node is not None else None
    if node is not None and major is not None and major >= MIN_NODE_MAJOR:
        return node
    reason = f"Node.js {MIN_NODE_MAJOR} or later is not installed"
    if os.environ.get("CI"):
        pytest.fail(f"{reason}, but CI must run the JavaScript tests.")
    pytest.skip(f"{reason}; the JavaScript tests run in CI.")


def test_there_are_javascript_tests() -> None:
    """The glob finds the test files, so a renamed folder can't make the run pass vacuously."""
    names = [path.name for path in JS_TESTS]
    assert "filters.test.mjs" in names
    assert "format.test.mjs" in names
    assert "health.test.mjs" in names
    assert "insights.test.mjs" in names
    assert "paging.test.mjs" in names
    assert "scales.test.mjs" in names
    assert "watches.test.mjs" in names


def test_javascript_unit_tests_pass() -> None:
    """Every JavaScript unit test passes under Node."""
    node = _require_node()
    result = subprocess.run(
        [node, "--test", *(str(path) for path in JS_TESTS)],
        cwd=REPO_ROOT,
        env={**os.environ, "TZ": TEST_TIME_ZONE},
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
