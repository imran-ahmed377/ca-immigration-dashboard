"""Shared pytest fixtures, including the guard that keeps every test off the network."""

from typing import NoReturn

import pytest
import requests
from requests.adapters import HTTPAdapter


def _fail_on_network_use(*_args: object, **_kwargs: object) -> NoReturn:
    """Stand in for a `requests` method and fail the test that called it.

    `pytest.fail` raises an exception that `except Exception` doesn't catch. The pipeline
    catches source errors by design (SPEC P4), so an ordinary exception could be swallowed
    there and the test would still pass.
    """
    pytest.fail("Test tried to use the network. Use a saved response from tests/fixtures/.")


@pytest.fixture(autouse=True)
def block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every `requests` call fail the test, without tests having to opt in."""
    # Covers requests.get() and friends, and every Session convenience method.
    monkeypatch.setattr(requests.Session, "request", _fail_on_network_use)
    # Covers prepared requests, because Session.send() never calls Session.request().
    monkeypatch.setattr(HTTPAdapter, "send", _fail_on_network_use)
