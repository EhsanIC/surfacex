"""Pure unit tests for the dashboard search-query parser (no database)."""

import pytest

from services.search_query import SearchSyntaxError, parse_search_query


def test_empty_query_is_empty_terms():
    query = parse_search_query("  ")
    assert query.free_text == []
    assert query.tech == []
    assert query.new is False
    assert query.cdn is None


def test_free_text_and_each_key():
    query = parse_search_query(
        "acme tech:WordPress port:443 status:200 title:login "
        "domain:Example.COM new:7d cdn:false extra words"
    )

    assert query.free_text == ["acme", "extra", "words"]
    assert query.tech == ["WordPress"]
    assert query.ports == [443]
    assert query.statuses == [200]
    assert query.titles == ["login"]
    assert query.domains == ["example.com"]
    assert query.new is True
    assert query.new_days == 7
    assert query.cdn is False


def test_quoted_values_keep_spaces():
    query = parse_search_query('title:"login page" tech:"Apache Tomcat"')

    assert query.titles == ["login page"]
    assert query.tech == ["Apache Tomcat"]
    assert query.free_text == []


def test_repeated_keys_accumulate_and_and_semantics_hold():
    query = parse_search_query("tech:nginx tech:php port:80 port:443")

    assert query.tech == ["nginx", "php"]
    assert query.ports == [80, 443]


def test_bare_new_means_unacknowledged_any_age():
    query = parse_search_query("new:")
    assert query.new is True
    assert query.new_days is None


def test_keys_are_case_insensitive():
    query = parse_search_query("TECH:nginx Port:8443 CDN:TRUE")

    assert query.tech == ["nginx"]
    assert query.ports == [8443]
    assert query.cdn is True


def test_colon_in_free_text_is_not_a_key_error():
    query = parse_search_query("12:30 https://www.example.com/")
    assert query.free_text == ["12:30", "https://www.example.com/"]


@pytest.mark.parametrize(
    "text,needle",
    [
        ("bogus:thing", "Unknown search key 'bogus:'"),
        ("finding:critial", "aren't collected yet"),
        ("port:banana", "Invalid port value"),
        ("port:99999", "out of range"),
        ("status:99", "out of range"),
        ("status:abc", "Invalid status value"),
        ("domain:bad!!host", "Invalid domain"),
        ("new:tomorrow", "Invalid new: value"),
        ("cdn:maybe", "Invalid cdn value"),
        ("tech:", "Missing value for tech:"),
        ('title:"unterminated', "Unterminated quote"),
    ],
)
def test_invalid_syntax_is_friendly(text, needle):
    with pytest.raises(SearchSyntaxError) as excinfo:
        parse_search_query(text)
    message = str(excinfo.value)
    assert needle in message
    # Every error explains the expected syntax, never a bare failure.
    assert "tech:wordpress" in message
