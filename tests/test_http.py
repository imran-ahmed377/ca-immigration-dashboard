"""Tests for the shared HTTP client, using a scripted transport and a fake clock."""

import io
from collections.abc import Iterable

import pytest
import requests
from requests.adapters import HTTPAdapter
from urllib3.exceptions import ReadTimeoutError

from tracker.errors import FetchError, NotFoundError
from tracker.http import HttpClient

URL = "https://example.com/feed"
USER_AGENT = "Tracker/1.0 (+https://example.com/repo)"

# Captured at import time, before the network guard in conftest.py replaces it.
REAL_SESSION_REQUEST = requests.Session.request

type Outcome = requests.Response | Exception


class FakeClock:
    """Clock that only moves when something sleeps, and remembers each sleep."""

    def __init__(self) -> None:
        """Start at an arbitrary time."""
        self.now = 100.0
        self.sleeps: list[float] = []

    def time(self) -> float:
        """Return the current fake time."""
        return self.now

    def sleep(self, seconds: float) -> None:
        """Move time forward instead of waiting."""
        self.sleeps.append(seconds)
        self.now += seconds


class FakeTransport:
    """Replacement for the network that plays back outcomes and records each request."""

    def __init__(self, clock: FakeClock) -> None:
        """Start with nothing scripted."""
        self._clock = clock
        self._outcomes: list[Outcome] = []
        self.requests: list[requests.PreparedRequest] = []
        self.timeouts: list[object] = []
        self.sent_at: list[float] = []

    def script(self, outcomes: Iterable[Outcome]) -> None:
        """Set the outcome of each upcoming request, in order."""
        self._outcomes = list(outcomes)

    def send(
        self,
        request: requests.PreparedRequest,
        stream: bool = False,
        timeout: object = None,
        *_rest: object,
    ) -> requests.Response:
        """Record the request, then return or raise the next scripted outcome."""
        self.requests.append(request)
        self.timeouts.append(timeout)
        self.sent_at.append(self._clock.now)
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        outcome.request = request
        outcome.url = request.url or ""
        return outcome


def _response(status: int, body: bytes = b"", **headers: str) -> requests.Response:
    """Build a response as the transport would return it."""
    response = requests.Response()
    response.status_code = status
    response.raw = io.BytesIO(body)
    response.headers.update(headers)
    return response


@pytest.fixture
def clock() -> FakeClock:
    """Provide the fake clock shared by the client and the transport."""
    return FakeClock()


@pytest.fixture
def transport(
    block_network: None, monkeypatch: pytest.MonkeyPatch, clock: FakeClock
) -> FakeTransport:
    """Swap the guard for a scripted transport, so `requests` runs but never connects."""
    fake = FakeTransport(clock)

    def send(
        _adapter: HTTPAdapter, request: requests.PreparedRequest, *args: object
    ) -> requests.Response:
        """Forward the adapter's call to the fake."""
        return fake.send(request, *args)

    monkeypatch.setattr(HTTPAdapter, "send", send)
    monkeypatch.setattr(requests.Session, "request", REAL_SESSION_REQUEST)
    return fake


@pytest.fixture
def client(transport: FakeTransport, clock: FakeClock) -> HttpClient:
    """Provide a client wired to the fake transport and clock."""
    return HttpClient(USER_AGENT, clock=clock.time, sleep=clock.sleep)


def test_get_success_returns_body(client: HttpClient, transport: FakeTransport) -> None:
    """A 200 response returns its raw bytes after a single request."""
    transport.script([_response(200, b"\xc3\xa9 body")])

    assert client.get(URL) == b"\xc3\xa9 body"
    assert len(transport.requests) == 1


def test_get_any_request_sends_configured_user_agent(
    client: HttpClient, transport: FakeTransport
) -> None:
    """Sites can see who is calling and where to find the project."""
    transport.script([_response(200)])

    client.get(URL)

    assert transport.requests[0].headers["User-Agent"] == USER_AGENT


def test_get_any_request_has_20_second_timeout(
    client: HttpClient, transport: FakeTransport
) -> None:
    """The timeout reaches the transport, because `requests` has none by default."""
    transport.script([_response(200)])

    client.get(URL)

    assert transport.timeouts == [20]


@pytest.mark.parametrize(
    "failure",
    [
        pytest.param(_response(500), id="http-500"),
        pytest.param(_response(503), id="http-503"),
        pytest.param(requests.ReadTimeout(), id="read-timeout"),
        pytest.param(requests.ConnectTimeout(), id="connect-timeout"),
        pytest.param(
            requests.ConnectionError(ReadTimeoutError(None, URL, "Read timed out.")),
            id="stalled-body",
        ),
    ],
)
def test_get_temporary_failure_is_retried(
    client: HttpClient, transport: FakeTransport, failure: Outcome
) -> None:
    """One 5xx response or timeout doesn't fail the fetch."""
    transport.script([failure, _response(200, b"ok")])

    assert client.get(URL) == b"ok"


def test_get_persistent_server_error_gives_up_after_two_retries(
    client: HttpClient, transport: FakeTransport, clock: FakeClock
) -> None:
    """Three requests in total, with a longer wait before each retry."""
    transport.script([_response(503)] * 3)

    with pytest.raises(FetchError, match=f"GET {URL} failed: HTTP 503"):
        client.get(URL)

    assert len(transport.requests) == 3
    assert clock.sleeps == [2, 4]


@pytest.mark.parametrize("status", [400, 403, 404, 429])
def test_get_client_error_is_not_retried(
    client: HttpClient, transport: FakeTransport, status: int
) -> None:
    """A 4xx response fails at once, because repeating the request wouldn't help."""
    transport.script([_response(status)])

    with pytest.raises(FetchError, match=f"HTTP {status}"):
        client.get(URL)

    assert len(transport.requests) == 1


@pytest.mark.parametrize("status", [404, 410])
def test_get_missing_page_raises_not_found_error(
    client: HttpClient, transport: FakeTransport, status: int
) -> None:
    """A page that doesn't exist has its own error, so a source can expect one (SPEC F5)."""
    transport.script([_response(status)])

    with pytest.raises(NotFoundError, match=f"HTTP {status}"):
        client.get(URL)


def test_get_forbidden_page_is_not_a_missing_page(
    client: HttpClient, transport: FakeTransport
) -> None:
    """Only 404 and 410 mean the page doesn't exist. A refusal is an ordinary failure."""
    transport.script([_response(403)])

    with pytest.raises(FetchError) as caught:
        client.get(URL)

    assert not isinstance(caught.value, NotFoundError)


def test_get_connection_failure_raises_stable_message_without_retry(
    client: HttpClient, transport: FakeTransport
) -> None:
    """The message leaves out library details, such as memory addresses, that vary per run."""
    transport.script([requests.ConnectionError("<HTTPSConnection object at 0x7f00>: refused")])

    with pytest.raises(FetchError) as caught:
        client.get(URL)

    assert str(caught.value) == f"GET {URL} failed: ConnectionError"
    assert len(transport.requests) == 1


def test_get_same_host_twice_waits_one_second(client: HttpClient, transport: FakeTransport) -> None:
    """Requests to one host are spaced out, even for different paths and schemes."""
    transport.script([_response(200), _response(200)])

    client.get("https://example.com/a")
    client.get("http://example.com/b")

    assert transport.sent_at == [100.0, 101.0]


def test_get_same_host_after_a_second_does_not_wait(
    client: HttpClient, transport: FakeTransport, clock: FakeClock
) -> None:
    """Time already spent elsewhere counts towards the gap."""
    transport.script([_response(200), _response(200)])

    client.get(URL)
    clock.now += 1
    client.get(URL)

    assert clock.sleeps == []


def test_get_different_hosts_do_not_wait(
    client: HttpClient, transport: FakeTransport, clock: FakeClock
) -> None:
    """The limit applies per host, so one site never slows down another."""
    transport.script([_response(200), _response(200)])

    client.get("https://example.com/")
    client.get("https://example.org/")

    assert clock.sleeps == []


def test_get_redirect_on_same_host_waits_one_second(
    client: HttpClient, transport: FakeTransport
) -> None:
    """A followed redirect is a second request, so it's rate limited too."""
    transport.script([_response(301, Location="/new"), _response(200, b"moved")])

    assert client.get("https://example.com/old") == b"moved"
    assert transport.sent_at == [100.0, 101.0]
