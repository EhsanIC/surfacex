import json

import pytest
import requests

from sources.base import SourceError
from sources.crtsh import CrtshSource


class FakeResponse:
    def __init__(self, body, status_code=200, headers=None, chunks=None):
        self.body = body if isinstance(body, bytes) else body.encode()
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


def entries(*values):
    return [{"name_value": value} for value in values]


def body(*values):
    return json.dumps(entries(*values)).encode()


def make_source(responses, **kwargs):
    session = FakeSession(responses)
    sleeps = []
    source = CrtshSource(
        base_url="https://crt.sh.test",
        sleep=sleeps.append,
        session=session,
        **kwargs,
    )
    return source, session, sleeps


class TestCrtshFetch:
    def test_parses_and_filters_unrelated_sans(self):
        source, session, _ = make_source(
            [
                FakeResponse(
                    body(
                        "www.example.com\n*.api.example.com",
                        "example.com",
                        "other-site.net\nwww.example.com",
                        "*.example.com",
                        "bad host",
                    )
                )
            ]
        )

        result = source.fetch("example.com", timeout=5)

        assert result.hosts == [
            "api.example.com",
            "example.com",
            "www.example.com",
        ]
        assert result.dropped == 2  # other-site.net and "bad host"

    def test_uses_encoded_params_and_streams(self):
        source, session, _ = make_source([FakeResponse(body("example.com"))])

        source.fetch("example.com", timeout=7)

        url, kwargs = session.calls[0]
        assert url == "https://crt.sh.test/"
        assert kwargs["params"] == {"q": "%.example.com", "output": "json"}
        assert kwargs["timeout"] == 7
        assert kwargs["stream"] is True

    def test_retries_once_on_502(self):
        source, session, sleeps = make_source(
            [
                FakeResponse(b"", status_code=502),
                FakeResponse(body("www.example.com")),
            ],
            retry_attempts=1,
            retry_delay=3.0,
        )

        result = source.fetch("example.com", timeout=5)

        assert result.hosts == ["www.example.com"]
        assert len(session.calls) == 2
        assert sleeps == [3.0]

    def test_gives_up_after_retries(self):
        source, session, sleeps = make_source(
            [
                FakeResponse(b"", status_code=502),
                FakeResponse(b"", status_code=504),
            ],
            retry_attempts=1,
        )

        with pytest.raises(SourceError, match="HTTP 504"):
            source.fetch("example.com", timeout=5)

        assert len(session.calls) == 2
        assert len(sleeps) == 1

    def test_retries_connection_errors(self):
        source, session, sleeps = make_source(
            [
                requests.ConnectionError("boom"),
                FakeResponse(body("www.example.com")),
            ],
            retry_attempts=1,
        )

        result = source.fetch("example.com", timeout=5)

        assert result.hosts == ["www.example.com"]
        assert len(session.calls) == 2
        assert len(sleeps) == 1

    def test_does_not_retry_client_errors(self):
        source, session, _ = make_source(
            [FakeResponse(b"", status_code=400)]
        )

        with pytest.raises(SourceError, match="HTTP 400"):
            source.fetch("example.com", timeout=5)

        assert len(session.calls) == 1

    def test_rejects_invalid_json(self):
        source, session, _ = make_source([FakeResponse(b"<html>oops</html>")])

        with pytest.raises(SourceError, match="invalid JSON"):
            source.fetch("example.com", timeout=5)

        assert len(session.calls) == 1

    def test_rejects_non_list_json(self):
        source, _, _ = make_source([FakeResponse(b'{"oops": true}')])

        with pytest.raises(SourceError, match="unexpected JSON"):
            source.fetch("example.com", timeout=5)

    def test_aborts_oversized_response(self):
        source, _, _ = make_source(
            [FakeResponse(b"x" * 100)],
            max_bytes=10,
        )

        with pytest.raises(SourceError, match="exceeded"):
            source.fetch("example.com", timeout=5)

    def test_rejects_invalid_domain_without_request(self):
        source, session, _ = make_source([])

        with pytest.raises(SourceError, match="invalid domain"):
            source.fetch("not a domain", timeout=5)

        assert session.calls == []
