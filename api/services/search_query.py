"""Shodan-style search query parsing for the dashboard ``q`` parameter.

Pure and database-free: text in, structured terms out (or a friendly
``SearchSyntaxError``). The dashboard endpoints turn the result into SQL
clauses; the dashboard UI composes this same string from its search box and
filter chips, so there is exactly one filtering path.

Grammar (all terms ANDed):
    free words            substring match (host/cname/program/title)
    tech:VALUE            technology contains VALUE (case-insensitive)
    port:N                HTTP service port OR open port on a host IP
    status:N              HTTP status code
    title:VALUE           service title contains VALUE
    domain:VALUE          host equals or sits under VALUE
    new: / new:7d         unacknowledged change, optionally within N days
    cdn:true|false        host has / has no CDN-flagged open port

Values may be double-quoted to contain spaces: ``title:"login page"``.
Unknown keys and malformed values are errors with an example-rich message,
never silent empty results. ``finding:`` is reserved: no findings are
collected yet, so it explains that instead of pretending to filter.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from services.hostnames import normalize_hostname

KEYS = ("tech", "port", "status", "title", "domain", "new", "cdn")
_KEY_SET = set(KEYS) | {"finding"}
_USAGE = (
    "Expected terms like: tech:wordpress port:443 status:200 "
    "title:login domain:example.com new:7d cdn:false — or plain words "
    "to search hosts and titles."
)


class SearchSyntaxError(ValueError):
    """User-facing query error; the API maps this to a friendly 400."""


@dataclass
class SearchQuery:
    free_text: list[str] = field(default_factory=list)
    tech: list[str] = field(default_factory=list)
    ports: list[int] = field(default_factory=list)
    statuses: list[int] = field(default_factory=list)
    titles: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    # new=False: no new-filter. new=True + new_days=None: unacknowledged at
    # any age. new=True + days=N: unacknowledged within the last N days.
    new: bool = False
    new_days: int | None = None
    cdn: bool | None = None


def _friendly(key: str, problem: str) -> SearchSyntaxError:
    if key == "finding":
        return SearchSyntaxError(
            "Findings aren't collected yet — there is no vulnerability "
            f"stage to search. {_USAGE}"
        )
    return SearchSyntaxError(f"{problem}. {_USAGE}")


def _tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    current: list[str] = []
    in_quotes = False
    started = False
    for char in text:
        if char == '"':
            in_quotes = not in_quotes
            started = True
            continue
        if char.isspace() and not in_quotes:
            if started:
                tokens.append("".join(current))
                current = []
                started = False
            continue
        current.append(char)
        started = True
    if in_quotes:
        raise SearchSyntaxError(
            f'Unterminated quote in search. {_USAGE}'
        )
    if started:
        tokens.append("".join(current))
    return tokens


def _int_value(key: str, value: str, *, lo: int, hi: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise _friendly(key, f"Invalid {key} value {value!r}") from None
    if not lo <= number <= hi:
        raise _friendly(key, f"{key} value {value!r} is out of range ({lo}–{hi})")
    return number


def parse_search_query(text: str | None) -> SearchQuery:
    """Parse dashboard search text into structured terms (AND semantics)."""
    query = SearchQuery()
    if not text or not text.strip():
        return query

    for token in _tokenize(text):
        prefix, sep, value = token.partition(":")
        key = prefix.strip().lower()
        if not sep or key not in _KEY_SET:
            if sep and "://" not in token and re.fullmatch(r"[a-z_]+", key):
                raise _friendly(key, f"Unknown search key '{prefix}:'")
            query.free_text.append(token)
            continue

        if key == "finding":
            raise _friendly(key, "")
        if key == "new" and not value.strip():
            # Bare new: = unacknowledged at any age (the "New changes" chip).
            query.new = True
            query.new_days = None
            continue
        if not value.strip():
            raise _friendly(key, f"Missing value for {key}:")
        value = value.strip()

        if key == "tech":
            query.tech.append(value)
        elif key == "title":
            query.titles.append(value)
        elif key == "port":
            query.ports.append(_int_value(key, value, lo=1, hi=65535))
        elif key == "status":
            query.statuses.append(_int_value(key, value, lo=100, hi=599))
        elif key == "domain":
            domain = normalize_hostname(value)
            if domain is None:
                raise _friendly(key, f"Invalid domain {value!r}")
            query.domains.append(domain)
        elif key == "new":
            match = re.fullmatch(r"(\d+)d", value.lower())
            if match is None:
                raise _friendly(
                    key, f"Invalid new: value {value!r} (try new:7d)"
                )
            query.new = True
            query.new_days = int(match.group(1))
        elif key == "cdn":
            lowered = value.lower()
            if lowered in ("true", "yes", "1"):
                query.cdn = True
            elif lowered in ("false", "no", "0"):
                query.cdn = False
            else:
                raise _friendly(
                    key, f"Invalid cdn value {value!r} (try cdn:true or cdn:false)"
                )

    return query


__all__ = ["KEYS", "SearchQuery", "SearchSyntaxError", "parse_search_query"]
