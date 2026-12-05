import json

import pytest

from sources.base import SourceError, SourceNotConfigured
from sources import virustotal
from sources.virustotal import VirusTotalSource, parse


def test_parse_reads_data_ids():
    payload = json.dumps(
        {
            "data": [
                {"id": "www.example.com"},
                {"id": "mail.example.com"},
            ],
            "links": {"next": "https://www.virustotal.com/api/v3/next"},
        }
    ).encode()

    assert parse(payload) == ["www.example.com", "mail.example.com"]


def test_parse_rejects_invalid_json():
    with pytest.raises(SourceError, match="invalid JSON"):
        parse(b"not json")


def test_parse_rejects_missing_id():
    with pytest.raises(SourceError, match="unexpected"):
        parse(b'{"data": [{"attributes": {}}]}')


def test_parse_rejects_wrong_shape():
    with pytest.raises(SourceError, match="unexpected"):
        parse(b'{"data": "www.example.com"}')


def test_missing_key_is_not_configured():
    with pytest.raises(SourceNotConfigured, match="no api key"):
        VirusTotalSource("")


def test_fetch_sends_api_key_and_first_page_limit(monkeypatch):
    calls = {}

    def fake_get(url, **kwargs):
        calls["url"] = url
        calls["kwargs"] = kwargs
        return json.dumps(
            {
                "data": [
                    {"id": "www.example.com"},
                    {"id": "other-site.net"},
                ]
            }
        ).encode()

    monkeypatch.setattr(virustotal, "get_bytes", fake_get)

    result = VirusTotalSource("secret", limit=40).fetch(
        "example.com", timeout=60
    )

    assert result.hosts == ["www.example.com"]
    assert result.dropped == 1
    assert calls["url"] == (
        "https://www.virustotal.com/api/v3/domains/example.com/subdomains"
    )
    assert calls["kwargs"]["headers"] == {"x-apikey": "secret"}
    assert calls["kwargs"]["params"] == {"limit": 40}
    assert calls["kwargs"]["timeout"] == 15
