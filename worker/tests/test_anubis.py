import pytest

from sources.base import SourceError
from sources import anubis
from sources.anubis import AnubisSource


def test_parse_accepts_json_array():
    assert anubis.parse(b'["www.example.com", "dev.example.com"]') == [
        "www.example.com",
        "dev.example.com",
    ]


def test_parse_rejects_invalid_json():
    with pytest.raises(SourceError, match="invalid JSON"):
        anubis.parse(b"not json")


def test_parse_rejects_wrong_shape():
    with pytest.raises(SourceError, match="unexpected"):
        anubis.parse(b'{"hosts": []}')


def test_fetch_uses_path_and_filters(monkeypatch):
    calls = {}

    def fake_get(url, **kwargs):
        calls["url"] = url
        calls["kwargs"] = kwargs
        return b'["www.example.com", "*.api.example.com", "other.net"]'

    monkeypatch.setattr(anubis, "get_bytes", fake_get)

    result = AnubisSource().fetch("example.com", timeout=60)

    assert result.hosts == ["api.example.com", "www.example.com"]
    assert result.dropped == 1
    assert calls["url"] == "https://anubisdb.com/anubis/subdomains/example.com"
    assert calls["kwargs"]["timeout"] == 15
