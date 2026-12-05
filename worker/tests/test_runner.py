from sources.base import FetchResult
from sources.runner import run_sources


class FakeSource:
    def __init__(self, name, hosts=None, error=None, log=None):
        self.name = name
        self.hosts = hosts or []
        self.error = error
        self.log = log if log is not None else []
        self.timeouts = []

    def fetch(self, domain, *, timeout):
        self.log.append(("start", self.name))
        self.timeouts.append(timeout)
        if self.error is not None:
            raise self.error
        self.log.append(("end", self.name))
        return FetchResult(hosts=list(self.hosts))


class TestRunSources:
    def test_runs_in_order_without_overlap(self):
        log = []
        sources = [
            FakeSource("a", ["a.example.com"], log=log),
            FakeSource("b", ["b.example.com"], log=log),
        ]
        sleeps = []

        results = run_sources(
            "example.com",
            sources,
            timeout=5,
            delay=2,
            sleep=sleeps.append,
        )

        assert log == [
            ("start", "a"),
            ("end", "a"),
            ("start", "b"),
            ("end", "b"),
        ]
        assert sleeps == [2]
        assert [r.name for r in results] == ["a", "b"]
        assert results[0].hosts == ["a.example.com"]

    def test_passes_timeout_to_every_source(self):
        sources = [FakeSource("a"), FakeSource("b")]

        run_sources(
            "example.com", sources, timeout=9, delay=1, sleep=lambda _: None
        )

        assert sources[0].timeouts == [9]
        assert sources[1].timeouts == [9]

    def test_one_failure_is_isolated(self):
        log = []
        sources = [
            FakeSource("broken", error=RuntimeError("boom"), log=log),
            FakeSource("good", ["ok.example.com"], log=log),
        ]

        results = run_sources(
            "example.com", sources, timeout=5, delay=0, sleep=lambda _: None
        )

        assert results[0].name == "broken"
        assert results[0].hosts == []
        assert "RuntimeError: boom" in results[0].error
        assert results[1].hosts == ["ok.example.com"]
        assert results[1].error is None
        # The second source still ran.
        assert ("end", "good") in log

    def test_tracks_dropped_from_the_source(self):
        class DropSource(FakeSource):
            def fetch(self, domain, *, timeout):
                return FetchResult(hosts=["a.example.com"], dropped=4)

        results = run_sources(
            "example.com",
            [DropSource("drop")],
            timeout=1,
            delay=0,
            sleep=lambda _: None,
        )

        assert results[0].dropped == 4

    def test_empty_source_list(self):
        assert run_sources("example.com", [], timeout=1, delay=0) == []
