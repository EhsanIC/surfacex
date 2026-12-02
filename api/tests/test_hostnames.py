"""Unit tests for hostname cleaning and scope checks (no database needed)."""

import pytest

from services.hostnames import clean_source, in_scope, normalize_hostname


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("WWW.Example.COM", "www.example.com"),
        ("example.com.", "example.com"),
        ("*.api.example.com", "api.example.com"),
        ("*.example.com.", "example.com"),
        ("  Example.com  ", "example.com"),
        ("_dmarc.example.com", "_dmarc.example.com"),
        ("a", "a"),
    ],
)
def test_normalize_hostname_valid(value: str, expected: str) -> None:
    assert normalize_hostname(value) == expected


@pytest.mark.parametrize(
    "value",
    ["", "   ", "-bad.example.com", "bad host", "*.", "a..b.example.com", "a-.example.com", ".example.com"],
)
def test_normalize_hostname_invalid(value: str) -> None:
    assert normalize_hostname(value) is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("SubFinder", "subfinder"),
        ("  crt_sh  ", "crt_sh"),
        ("x" * 32, "x" * 32),
    ],
)
def test_clean_source_valid(value: str, expected: str) -> None:
    assert clean_source(value) == expected


@pytest.mark.parametrize(
    "value",
    ["", "   ", "not a tag!", "x" * 33],
)
def test_clean_source_invalid_becomes_unknown(value: str) -> None:
    assert clean_source(value) == "unknown"


@pytest.mark.parametrize(
    ("hostname", "scope", "expected"),
    [
        # exact match
        ("example.com", ["example.com"], True),
        # deep subdomain
        ("api.example.com", ["example.com"], True),
        ("a.b.example.com", ["example.com"], True),
        # wildcard scope entry, including the apex
        ("api.example.com", ["*.example.com"], True),
        ("example.com", ["*.example.com"], True),
        # the check normalizes its own input (it must not trust the caller)
        ("API.Example.COM", ["example.com"], True),
        ("API.Example.COM", ["Example.COM"], True),
        # trailing dot on the scope entry
        ("api.example.com", ["example.com."], True),
        # lookalikes and unrelated hosts
        ("notexample.com", ["example.com"], False),
        ("example.com.evil.com", ["example.com"], False),
        ("evil.com", ["example.com"], False),
        # empty scope
        ("example.com", [], False),
    ],
)
def test_in_scope(hostname: str, scope: list[str], expected: bool) -> None:
    assert in_scope(hostname, scope) is expected
