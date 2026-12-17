"""Shared HTTP client: User-Agent, timeout, retries with backoff, and per-host rate limit."""

import logging
import time
from collections.abc import Callable, Mapping
from urllib.parse import urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.exceptions import ReadTimeoutError

from tracker.errors import FetchError, NotFoundError

# Limits from SPEC P7. One retry follows each delay, so there are at most two.
TIMEOUT_SECONDS = 20
RETRY_DELAYS_SECONDS = (2, 4)
MIN_SECONDS_BETWEEN_REQUESTS = 1

_FIRST_SERVER_ERROR = 500
# "Not Found" and "Gone": the page doesn't exist, which some sources expect at times.
_MISSING_PAGE_STATUSES = frozenset({404, 410})

logger = logging.getLogger(__name__)


class _TemporaryFetchError(FetchError):
    """A failure that may go away if the request is repeated."""


class _RateLimitedAdapter(HTTPAdapter):
    """Transport that spaces out requests to the same host.

    Limiting here instead of in `HttpClient.get` also covers redirects, which `requests`
    follows internally.
    """

    def __init__(self, clock: Callable[[], float], sleep: Callable[[float], None]) -> None:
        """Create the transport with the given time functions."""
        super().__init__()
        self._clock = clock
        self._sleep = sleep
        self._last_sent_at: dict[str, float] = {}

    def send(
        self,
        request: requests.PreparedRequest,
        stream: bool = False,
        timeout: float | tuple[float, float] | tuple[float, None] | None = None,
        verify: bool | str = True,
        cert: bytes | str | tuple[bytes | str, bytes | str] | None = None,
        proxies: Mapping[str, str] | None = None,
    ) -> requests.Response:
        """Wait until the host may be contacted again, then send the request."""
        self._wait_for_turn(urlsplit(request.url or "").hostname or "")
        return super().send(request, stream, timeout, verify, cert, proxies)

    def _wait_for_turn(self, host: str) -> None:
        """Sleep if the last request to `host` was too recent, then record this one."""
        last_sent_at = self._last_sent_at.get(host)
        if last_sent_at is not None:
            wait = last_sent_at + MIN_SECONDS_BETWEEN_REQUESTS - self._clock()
            if wait > 0:
                self._sleep(wait)
        self._last_sent_at[host] = self._clock()


class HttpClient:
    """Downloads pages politely. Share one instance so the rate limit covers every source."""

    def __init__(
        self,
        user_agent: str,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Create a client.

        Args:
            user_agent: Sent with every request to identify this project.
            clock: Returns the current time in seconds. Tests replace it.
            sleep: Waits for a number of seconds. Tests replace it.
        """
        self._sleep = sleep
        self._session = requests.Session()
        self._session.headers["User-Agent"] = user_agent

        # One adapter for both schemes, so http and https requests to a host share a limit.
        adapter = _RateLimitedAdapter(clock, sleep)
        self._session.mount("https://", adapter)
        self._session.mount("http://", adapter)

    def get(self, url: str) -> bytes:
        """Download `url`, retrying timeouts and 5xx responses.

        Returns:
            The response body.

        Raises:
            FetchError: If the request fails for good.
        """
        for delay in RETRY_DELAYS_SECONDS:
            try:
                return self._get_once(url)
            except _TemporaryFetchError as err:
                logger.warning("%s; retrying in %s s", err, delay)
                self._sleep(delay)
        # Last attempt: any error now goes to the caller.
        return self._get_once(url)

    def _get_once(self, url: str) -> bytes:
        """Make one attempt, and raise `_TemporaryFetchError` if another is worthwhile."""
        # Report only the exception's type. Its text can vary between runs, and fetch errors
        # end up in meta.json, which must not change without a real reason.
        try:
            response = self._session.get(url, timeout=TIMEOUT_SECONDS)
        except requests.RequestException as err:
            error = _TemporaryFetchError if _is_timeout(err) else FetchError
            raise error(f"GET {url} failed: {type(err).__name__}") from err

        if response.status_code >= _FIRST_SERVER_ERROR:
            raise _TemporaryFetchError(f"GET {url} failed: HTTP {response.status_code}")
        if response.status_code in _MISSING_PAGE_STATUSES:
            raise NotFoundError(f"GET {url} failed: HTTP {response.status_code}")
        if not response.ok:
            raise FetchError(f"GET {url} failed: HTTP {response.status_code}")
        return response.content


def _is_timeout(err: requests.RequestException) -> bool:
    """Return whether `err` is a timeout, including one partway through the body.

    `requests` reports a stalled body as a `ConnectionError` wrapping urllib3's timeout.
    """
    return isinstance(err, requests.Timeout) or any(
        isinstance(arg, ReadTimeoutError) for arg in err.args
    )
