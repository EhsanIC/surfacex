import pytest

from sources.base import SourceError
from sources import hackertarget
from sources.hackertarget import HackerTargetSource


def test_parse_keeps_host_before_comma():
    payload = b"www.example.com,93.184.216.34\nmail.example.com,93.184.216.34\n"

    assert hackertarget.parse(payload) == [
        "www.example.com",
        "mail.example.com",
    ]


def test_parse_returns_empty_for_no_records():
    assert hackertarget.parse(b"No records found") == []


def test_parse_raises_on_error_text():
    with pytest.raises(SourceError, match="error"):
        hackertarget.parse(b"error: invalid host")


def test_parse_raises_on_quota_text():
    with pytest.raises(SourceError, match="API count exceeded"):
        hackertarget.parse(b"API count exceeded - increase quota")


def test_parse_raises_on_html():
    with pytest.raises(SourceError, match="HTML"):
        hackertarget.parse(b"<!DOCTYPE html><html></html>")


def test_fetch_uses_query_and_filters(monkeypatch):
    calls = {}

    def fake_get(url, **kwargs):
        calls["url"] = url
        calls["kwargs"] = kwargs
        return b"www.example.com,1.2.3.4\nother.net,5.6.7.8\n"

    monkeypatch.setattr(hackertarget, "get_bytes", fake_get)

    result = HackerTargetSource().fetch("example.com", timeout=60)

    assert result.hosts == ["www.example.com"]
    assert result.dropped == 1
    assert calls["url"] == "https://api.hackertarget.com/hostsearch/"
    assert calls["kwargs"]["params"] == {"q": "example.com"}
    assert calls["kwargs"]["timeout"] == 15
