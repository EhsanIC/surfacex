import pytest

from sources.base import SourceError
from sources import wayback
from sources.wayback import WaybackSource


def test_parse_extracts_clean_hostnames():
    payload = (
        b"http://www.example.com/path\n"
        b"https://api.example.com:443/\n"
        b"http://user@mail.example.com/foo\n"
    )

    assert wayback.parse(payload) == [
        "www.example.com",
        "api.example.com",
        "mail.example.com",
    ]


def test_parse_skips_bad_lines():
    payload = b"http://www.example.com/\nnot a url\n\n"

    assert wayback.parse(payload) == ["www.example.com"]


def test_parse_raises_on_html():
    with pytest.raises(SourceError, match="HTML"):
        wayback.parse(b"<!DOCTYPE html><html></html>")


def test_parse_empty_body():
    assert wayback.parse(b"") == []


def test_fetch_uses_cdx_params_and_filters(monkeypatch):
    calls = {}

    def fake_get(url, **kwargs):
        calls["url"] = url
        calls["kwargs"] = kwargs
        return (
            b"http://www.example.com/a\n"
            b"http://other.net/b\n"
            b"https://example.com/\n"
        )

    monkeypatch.setattr(wayback, "get_bytes", fake_get)

    result = WaybackSource().fetch("example.com", timeout=60)

    assert result.hosts == ["example.com", "www.example.com"]
    assert result.dropped == 1
    assert calls["url"] == "https://web.archive.org/cdx/search/cdx"
    assert calls["kwargs"]["params"] == {
        "url": "*.example.com",
        "fl": "original",
        "collapse": "urlkey",
        "output": "txt",
    }
    assert calls["kwargs"]["timeout"] == 30
