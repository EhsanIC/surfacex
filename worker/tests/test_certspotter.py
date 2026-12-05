import json

import pytest

from sources.base import SourceError
from sources import certspotter
from sources.certspotter import CertSpotterSource


def test_parse_flattens_dns_names():
    payload = json.dumps(
        [
            {"dns_names": ["*.example.com", "www.example.com"]},
            {"dns_names": ["api.example.com"]},
        ]
    ).encode()

    assert certspotter.parse(payload) == [
        "*.example.com",
        "www.example.com",
        "api.example.com",
    ]


def test_parse_rejects_invalid_json():
    with pytest.raises(SourceError, match="invalid JSON"):
        certspotter.parse(b"<html>")


def test_parse_rejects_missing_dns_names():
    with pytest.raises(SourceError, match="unexpected"):
        certspotter.parse(b'[{"id": "1"}]')


def test_parse_rejects_non_list():
    with pytest.raises(SourceError, match="unexpected"):
        certspotter.parse(b'{"issuances": []}')


def test_fetch_uses_params_and_filters(monkeypatch):
    calls = {}

    def fake_get(url, **kwargs):
        calls["url"] = url
        calls["kwargs"] = kwargs
        return json.dumps(
            [
                {"dns_names": ["*.example.com", "www.example.com"]},
                {"dns_names": ["other-site.net"]},
            ]
        ).encode()

    monkeypatch.setattr(certspotter, "get_bytes", fake_get)

    result = CertSpotterSource().fetch("example.com", timeout=60)

    assert result.hosts == ["example.com", "www.example.com"]
    assert result.dropped == 1
    assert calls["url"] == "https://api.certspotter.com/v1/issuances"
    assert calls["kwargs"]["params"] == {
        "domain": "example.com",
        "include_subdomains": "true",
        "expand": "dns_names",
    }
