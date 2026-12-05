import pytest

from sources.base import SourceError
from sources import subdomaincenter
from sources.subdomaincenter import SubdomainCenterSource


def test_parse_accepts_json_array():
    assert subdomaincenter.parse(b'["www.example.com", "api.example.com"]') == [
        "www.example.com",
        "api.example.com",
    ]


def test_parse_rejects_invalid_json():
    with pytest.raises(SourceError, match="invalid JSON"):
        subdomaincenter.parse(b"<html>")


def test_parse_rejects_wrong_shape():
    with pytest.raises(SourceError, match="unexpected"):
        subdomaincenter.parse(b'{"subdomains": []}')


def test_fetch_filters_and_dedupes(monkeypatch):
    calls = {}

    def fake_get(url, **kwargs):
        calls["url"] = url
        calls["kwargs"] = kwargs
        return (
            b'["www.example.com", "*.api.example.com", '
            b'"other-site.net", "WWW.example.com"]'
        )

    monkeypatch.setattr(subdomaincenter, "get_bytes", fake_get)
    source = SubdomainCenterSource()

    result = source.fetch("example.com", timeout=60)

    assert result.hosts == ["api.example.com", "www.example.com"]
    assert result.dropped == 1
    assert calls["url"] == "https://api.subdomain.center/"
    assert calls["kwargs"]["params"] == {"domain": "example.com"}
    assert calls["kwargs"]["timeout"] == 15
