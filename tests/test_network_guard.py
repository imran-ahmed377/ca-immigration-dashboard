"""Tests that the autouse guard in conftest.py blocks every way of calling `requests`."""

from collections.abc import Callable

import pytest
import requests

# The .invalid domain never resolves, so a broken guard still can't reach a real site.
BLOCKED_URL = "https://guard.invalid/"


def _send_prepared_request() -> None:
    """Send a prepared request, which bypasses `Session.request`."""
    requests.Session().send(requests.Request("GET", BLOCKED_URL).prepare())


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda: requests.get(BLOCKED_URL), id="module-function"),
        pytest.param(lambda: requests.Session().get(BLOCKED_URL), id="session-method"),
        pytest.param(_send_prepared_request, id="prepared-request"),
    ],
)
def test_network_guard_any_requests_call_fails_test(call: Callable[[], object]) -> None:
    """Each entry point into `requests` raises pytest's own failure exception."""
    with pytest.raises(pytest.fail.Exception, match="tried to use the network"):
        call()


def test_network_guard_broad_except_does_not_hide_failure() -> None:
    """A pipeline-style `except Exception` boundary can't swallow the guard's failure."""

    def fetch_inside_error_boundary() -> None:
        """Mimic the pipeline's per-source boundary around a network call."""
        try:
            requests.get(BLOCKED_URL)
        except Exception:
            return

    with pytest.raises(pytest.fail.Exception):
        fetch_inside_error_boundary()
