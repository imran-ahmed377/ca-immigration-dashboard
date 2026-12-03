"""Tests for the shared exception hierarchy."""

import pytest

from tracker.errors import ConfigError, FetchError, ParseError, TrackerError, ValidationError


@pytest.mark.parametrize("error", [ConfigError, FetchError, ParseError, ValidationError])
def test_errors_every_specific_error_is_a_tracker_error(error: type[Exception]) -> None:
    """Callers can catch any deliberate pipeline error with one `except TrackerError`."""
    assert issubclass(error, TrackerError)
