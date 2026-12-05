import pytest

from sources import (
    SOURCES,
    SourceNotConfigured,
    build_sources,
    enabled_sources,
)


def test_registry_contains_every_documented_source():
    assert list(SOURCES) == [
        "subdomaincenter",
        "anubis",
        "hackertarget",
        "certspotter",
        "wayback",
        "chaos",
        "virustotal",
        "subfinder",
        "crtsh",
    ]


def test_order_is_preserved():
    selection = build_sources(["crtsh", "wayback", "anubis"])

    assert [source.name for source in selection.sources] == [
        "crtsh",
        "wayback",
        "anubis",
    ]


def test_unknown_source_is_fatal():
    with pytest.raises(ValueError, match="unknown source"):
        build_sources(["crtsh", "nope"])


def test_keyed_sources_are_skipped_without_keys():
    selection = build_sources(["chaos", "virustotal", "crtsh"])

    assert [source.name for source in selection.sources] == ["crtsh"]
    assert selection.skipped == {
        "chaos": "no api key",
        "virustotal": "no api key",
    }


def test_keyed_sources_are_built_with_keys():
    selection = build_sources(
        ["chaos", "virustotal"],
        chaos_api_key="chaos-secret",
        virustotal_api_key="vt-secret",
    )

    assert [source.name for source in selection.sources] == [
        "chaos",
        "virustotal",
    ]
    assert selection.skipped == {}


def test_enabled_sources_returns_only_usable_sources():
    sources = enabled_sources(["chaos", "crtsh"])

    assert [source.name for source in sources] == ["crtsh"]


def test_subfinder_can_be_built_but_is_never_implicit():
    assert "subfinder" not in enabled_sources(["crtsh"])
    selection = build_sources(["subfinder"])

    assert [source.name for source in selection.sources] == ["subfinder"]


def test_missing_key_error_is_specific():
    with pytest.raises(SourceNotConfigured, match="no api key"):
        SOURCES["chaos"]({})
