import pytest
import requests

from sources.base import SourceError
from sources.http import USER_AGENT, get_bytes


class FakeResponse:
    def __init__(self, body=b"ok", status_code=200, headers=None, chunks=None):
        self.body = body
        self.status_code = status_code
        self.headers = headers or {}
        self._chunks = chunks
        self.closed = False

    def iter_content(self, chunk_size=1):
        if self._chunks is not None:
            yield from self._chunks
        else:
            yield self.body

    def close(self):
        self.closed = True


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make_session(responses):
    return FakeSession(responses)


def call(session, **kwargs):
    defaults = {
        "timeout": 5,
        "max_bytes": 1024,
        "retry_attempts": 1,
    }
    defaults.update(kwargs)
    return get_bytes("https://source.test/path", session=session, **defaults)


class TestGetBytes:
    def test_sets_user_agent_and_passes_params(self):
        session = make_session([FakeResponse(b"body")])

        result = call(session, params={"q": "example.com"})

        assert result == b"body"
        url, kwargs = session.calls[0]
        assert url == "https://source.test/path"
        assert kwargs["params"] == {"q": "example.com"}
        assert kwargs["headers"]["User-Agent"] == USER_AGENT
        assert kwargs["stream"] is True
        assert kwargs["timeout"] == 5

    def test_extra_headers_are_included(self):
        session = make_session([FakeResponse()])

        call(session, headers={"x-apikey": "secret"})

        _, kwargs = session.calls[0]
        assert kwargs["headers"]["x-apikey"] == "secret"
        assert kwargs["headers"]["User-Agent"] == USER_AGENT

    def test_retries_on_5xx_then_succeeds(self):
        first = FakeResponse(b"", status_code=502)
        session = make_session([first, FakeResponse(b"ok")])

        assert call(session) == b"ok"
        assert len(session.calls) == 2
        assert first.closed is True

    def test_retries_on_429_then_succeeds(self):
        first = FakeResponse(b"", status_code=429)
        session = make_session([first, FakeResponse(b"ok")])

        assert call(session) == b"ok"
        assert len(session.calls) == 2
        assert first.closed is True

    def test_retries_on_timeout_then_succeeds(self):
        session = make_session(
            [requests.Timeout("slow"), FakeResponse(b"ok")]
        )

        assert call(session) == b"ok"
        assert len(session.calls) == 2

    def test_gives_up_after_one_retry(self):
        session = make_session(
            [
                FakeResponse(b"", status_code=500),
                FakeResponse(b"", status_code=503),
            ]
        )

        with pytest.raises(SourceError, match="HTTP 503"):
            call(session)
        assert len(session.calls) == 2

    def test_retry_attempts_zero_means_one_call(self):
        session = make_session([FakeResponse(b"", status_code=500)])

        with pytest.raises(SourceError, match="HTTP 500"):
            call(session, retry_attempts=0)
        assert len(session.calls) == 1

    def test_does_not_retry_404(self):
        session = make_session([FakeResponse(b"", status_code=404)])

        with pytest.raises(SourceError, match="HTTP 404"):
            call(session)
        assert len(session.calls) == 1

    def test_does_not_retry_401_or_403(self):
        for status in (401, 403):
            session = make_session([FakeResponse(b"", status_code=status)])

            with pytest.raises(SourceError, match=f"HTTP {status}"):
                call(session)
            assert len(session.calls) == 1

    def test_enforces_byte_cap(self):
        response = FakeResponse(b"x" * 100)
        session = make_session([response])

        with pytest.raises(SourceError, match="larger than 10 bytes"):
            call(session, max_bytes=10)
        assert response.closed is True

    def test_streams_in_chunks(self):
        session = make_session(
            [FakeResponse(chunks=[b"ab", b"cd", b"ef"])]
        )

        assert call(session, max_bytes=10) == b"abcdef"

    def test_connection_error_is_a_source_error(self):
        session = make_session(
            [requests.ConnectionError("down"), requests.ConnectionError("down")]
        )

        with pytest.raises(SourceError, match="ConnectionError"):
            call(session)
        assert len(session.calls) == 2
