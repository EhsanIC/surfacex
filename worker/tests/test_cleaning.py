from cleaning import clean_hosts, in_domain, merge_sources, normalize_hostname
from sources.base import SourceResult


class TestNormalizeHostname:
    def test_lowercases_and_strips(self):
        assert normalize_hostname("  WWW.Example.COM.  ") == "www.example.com"

    def test_strips_wildcard(self):
        assert normalize_hostname("*.api.example.com") == "api.example.com"

    def test_strips_trailing_dots(self):
        assert normalize_hostname("www.example.com..") == "www.example.com"

    def test_accepts_underscores(self):
        assert normalize_hostname("_dmarc.example.com") == "_dmarc.example.com"

    def test_accepts_punycode(self):
        assert normalize_hostname("xn--bcher-kva.example.com") == "xn--bcher-kva.example.com"

    def test_rejects_single_label(self):
        assert normalize_hostname("localhost") is None

    def test_rejects_spaces(self):
        assert normalize_hostname("not a hostname") is None

    def test_rejects_empty(self):
        assert normalize_hostname("") is None
        assert normalize_hostname("   ") is None

    def test_rejects_double_dots(self):
        assert normalize_hostname("www..example.com") is None

    def test_rejects_hyphen_edges(self):
        assert normalize_hostname("-bad.example.com") is None
        assert normalize_hostname("bad-.example.com") is None

    def test_rejects_mid_string_star(self):
        assert normalize_hostname("www.*.example.com") is None

    def test_rejects_unicode(self):
        assert normalize_hostname("münich.example.com") is None

    def test_rejects_label_over_63(self):
        assert normalize_hostname("a" * 64 + ".example.com") is None

    def test_rejects_name_over_253(self):
        label = "a" * 60
        long_name = ".".join([label] * 5) + ".com"
        assert len(long_name) > 253
        assert normalize_hostname(long_name) is None

    def test_rejects_non_string(self):
        assert normalize_hostname(None) is None
        assert normalize_hostname(42) is None


class TestInDomain:
    def test_exact(self):
        assert in_domain("example.com", "example.com") is True

    def test_subdomain(self):
        assert in_domain("www.example.com", "example.com") is True

    def test_unrelated(self):
        assert in_domain("other-site.net", "example.com") is False

    def test_suffix_trick(self):
        assert in_domain("notexample.com", "example.com") is False

    def test_wildcard_domain(self):
        assert in_domain("www.example.com", "*.example.com") is True


class TestCleanHosts:
    def test_dedupes_and_counts_invalid(self):
        hosts, invalid = clean_hosts(
            [
                "WWW.example.com",
                "www.example.com.",
                "*.api.example.com",
                "bad host",
                "api.example.com",
            ],
            "crtsh",
        )
        assert hosts == ["www.example.com", "api.example.com"]
        assert invalid == 1


class TestMergeSources:
    def test_merges_and_sorts(self):
        merged = merge_sources(
            [
                SourceResult("wayback", ["b.example.com", "a.example.com"]),
                SourceResult("crtsh", ["a.example.com"]),
            ]
        )
        assert merged == [
            {"hostname": "a.example.com", "sources": ["crtsh", "wayback"]},
            {"hostname": "b.example.com", "sources": ["wayback"]},
        ]
