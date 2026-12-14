import pytest

from sources.base import FetchResult
from stages.subdomains import AllSourcesFailed
from stages.subdomains import run as run_stage


class FakeSource:
    def __init__(self, name, hosts=None, dropped=0, error=None):
        self.name = name
        self.hosts = hosts or []
        self.dropped = dropped
        self.error = error

    def fetch(self, domain, *, timeout):
        if self.error is not None:
            raise self.error
        return FetchResult(hosts=list(self.hosts), dropped=self.dropped)


class TestSubdomainStage:
    def test_merges_sources_per_host(self):
        sources = [
            FakeSource(
                "crtsh",
                ["WWW.example.com", "*.api.example.com", "bad host"],
            ),
            FakeSource(
                "wayback",
                ["www.example.com", "mail.example.com"],
                dropped=2,
            ),
        ]

        payload = run_stage(
            "example.com",
            sources,
            timeout=5,
            delay=0,
            sleep=lambda _: None,
            requested_stages=["subdomains"],
        )

        assert payload["stages_ran"] == ["subdomains"]
        assert payload["subdomains"] == [
            {"hostname": "api.example.com", "sources": ["crtsh"]},
            {"hostname": "mail.example.com", "sources": ["wayback"]},
            {"hostname": "www.example.com", "sources": ["crtsh", "wayback"]},
        ]
        assert payload["raw"]["domain"] == "example.com"
        assert payload["raw"]["requested_stages"] == ["subdomains"]
        assert payload["raw"]["unsupported_stages"] == []
        assert payload["raw"]["sources"]["crtsh"] == {
            "status": "ok",
            "count": 2,
            "dropped": 1,
            "duration_ms": payload["raw"]["sources"]["crtsh"]["duration_ms"],
            "error": None,
        }
        assert payload["raw"]["sources"]["wayback"]["dropped"] == 2

    def test_reports_unsupported_stages_but_still_completes(self):
        payload = run_stage(
            "example.com",
            [FakeSource("crtsh", ["www.example.com"])],
            timeout=5,
            delay=0,
            sleep=lambda _: None,
            requested_stages=["subdomains", "nuclei"],
        )

        assert payload["stages_ran"] == ["subdomains"]
        assert payload["raw"]["unsupported_stages"] == ["nuclei"]

    def test_all_sources_failed_raises(self):
        sources = [
            FakeSource("crtsh", error=RuntimeError("down")),
            FakeSource("wayback", error=RuntimeError("also down")),
        ]

        with pytest.raises(AllSourcesFailed, match="all sources failed"):
            run_stage(
                "example.com",
                sources,
                timeout=5,
                delay=0,
                sleep=lambda _: None,
            )

    def test_skipped_sources_are_recorded_in_raw(self):
        payload = run_stage(
            "example.com",
            [FakeSource("crtsh", ["www.example.com"])],
            timeout=5,
            delay=0,
            sleep=lambda _: None,
            skipped_sources={"chaos": "no api key"},
        )

        assert payload["subdomains"] == [
            {"hostname": "www.example.com", "sources": ["crtsh"]}
        ]
        assert payload["raw"]["skipped_sources"] == {"chaos": "no api key"}
        assert payload["raw"]["sources"]["chaos"] == {
            "status": "skipped",
            "count": 0,
            "dropped": 0,
            "duration_ms": 0,
            "error": "no api key",
        }

    def test_everything_skipped_raises_with_reasons(self):
        with pytest.raises(AllSourcesFailed, match="chaos: no api key"):
            run_stage(
                "example.com",
                [],
                timeout=5,
                delay=0,
                sleep=lambda _: None,
                skipped_sources={"chaos": "no api key"},
            )

    def test_failed_and_skipped_sources_are_both_reported(self):
        with pytest.raises(AllSourcesFailed) as excinfo:
            run_stage(
                "example.com",
                [FakeSource("crtsh", error=RuntimeError("down"))],
                timeout=5,
                delay=0,
                sleep=lambda _: None,
                skipped_sources={"chaos": "no api key"},
            )

        message = str(excinfo.value)
        assert "crtsh: RuntimeError: down" in message
        assert "chaos: skipped (no api key)" in message

    def test_one_source_with_zero_hosts_still_completes(self):
        payload = run_stage(
            "example.com",
            [
                FakeSource("crtsh", []),
                FakeSource("wayback", error=RuntimeError("down")),
            ],
            timeout=5,
            delay=0,
            sleep=lambda _: None,
        )

        assert payload["subdomains"] == []
        assert payload["raw"]["sources"]["crtsh"]["status"] == "ok"
        assert payload["raw"]["sources"]["wayback"]["status"] == "error"
        assert "down" in payload["raw"]["sources"]["wayback"]["error"]
