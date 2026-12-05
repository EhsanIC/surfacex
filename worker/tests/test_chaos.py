import json

import pytest

from sources.base import SourceError, SourceNotConfigured
from sources import chaos
from sources.chaos import ChaosSource, parse


def test_parse_joins_relative_labels_and_skips_wildcards():
    payload = json.dumps(
        {
            "domain": "example.com",
            "subdomains": [
                "www",
                "mail.example.com",
                "*.dev",
                "api",
            ],
        }
    ).encode()

    assert parse(payload, "example.com") == [
        "www.example.com",
        "mail.example.com",
        "api.example.com",
    ]


def test_parse_rejects_invalid_json():
    with pytest.raises(SourceError, match="invalid JSON"):
        parse(b"<html>", "example.com")


def test_parse_rejects_wrong_shape():
    with pytest.raises(SourceError, match="unexpected"):
        parse(b'{"subdomains": "www"}', "example.com")


def test_missing_key_is_not_configured():
    with pytest.raises(SourceNotConfigured, match="no api key"):
        ChaosSource("")


def test_fetch_sends_authorization_and_filters(monkeypatch):
    calls = {}

    def fake_get(url, **kwargs):
        calls["url"] = url
        calls["kwargs"] = kwargs
        return json.dumps(
            {
                "subdomains": [
                    "www",
                    "mail.example.com",
                    "other-site.net",
                ]
            }
        ).encode()

    monkeypatch.setattr(chaos, "get_bytes", fake_get)

    result = ChaosSource("secret").fetch("example.com", timeout=60)

    assert result.hosts == ["mail.example.com", "www.example.com"]
    assert result.dropped == 1
    assert calls["url"] == (
        "https://dns.projectdiscovery.io/dns/example.com/subdomains"
    )
    assert calls["kwargs"]["headers"] == {"Authorization": "secret"}
    assert calls["kwargs"]["timeout"] == 15
