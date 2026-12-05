from types import SimpleNamespace

import pytest

import main
from client import ApiError
from stages.subdomains import AllSourcesFailed


class FakeClient:
    def __init__(self, jobs):
        self.jobs = list(jobs)
        self.results = []
        self.fails = []

    def next_job(self):
        if not self.jobs:
            return None
        item = self.jobs.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def post_results(self, job_id, payload):
        self.results.append((job_id, payload))
        return {"status": "ok", "found": 1, "new": 1, "updated": 0, "dropped": 0}

    def post_fail(self, job_id, error):
        self.fails.append((job_id, error))


def settings(**overrides):
    values = {
        "source_timeout": 5.0,
        "source_delay": 0.0,
        "error_backoff_seconds": 5.0,
        "poll_interval": 1.0,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def payload():
    return {
        "stages_ran": ["subdomains"],
        "subdomains": [{"hostname": "www.example.com", "sources": ["crtsh"]}],
        "raw": {
            "domain": "example.com",
            "sources": {"crtsh": {"count": 1}},
        },
    }


def job(stages=None):
    return {
        "id": 12,
        "program_id": 3,
        "domain": "example.com",
        "stages": stages or ["subdomains"],
    }


class TestRunForever:
    def test_success_posts_results(self, monkeypatch):
        calls = []

        def fake_stage(domain, sources, **kwargs):
            calls.append((domain, kwargs))
            return payload()

        monkeypatch.setattr(main, "run_subdomains_stage", fake_stage)
        client = FakeClient([job()])
        sleeps = []

        main.run_forever(
            client,
            settings(),
            ["crtsh"],
            sleep=sleeps.append,
            once=True,
        )

        assert calls[0][0] == "example.com"
        assert calls[0][1]["requested_stages"] == ["subdomains"]
        assert client.results == [(12, payload())]
        assert client.fails == []
        assert sleeps == []

    def test_skipped_sources_are_passed_to_the_stage(self, monkeypatch):
        calls = []

        def fake_stage(domain, sources, **kwargs):
            calls.append(kwargs)
            return payload()

        monkeypatch.setattr(main, "run_subdomains_stage", fake_stage)
        client = FakeClient([job()])

        main.run_forever(
            client,
            settings(),
            [],
            sleep=lambda _: None,
            once=True,
            skipped_sources={"chaos": "no api key"},
        )

        assert calls[0]["skipped_sources"] == {"chaos": "no api key"}

    def test_no_job_once_exits(self):
        client = FakeClient([])
        sleeps = []

        main.run_forever(
            client, settings(), [], sleep=sleeps.append, once=True
        )

        assert client.results == []
        assert client.fails == []
        assert sleeps == []

    def test_unsupported_only_fails_without_running_stage(self, monkeypatch):
        def fake_stage(*args, **kwargs):
            raise AssertionError("stage must not run")

        monkeypatch.setattr(main, "run_subdomains_stage", fake_stage)
        client = FakeClient([job(stages=["dns"])])

        main.run_forever(
            client, settings(), [], sleep=lambda _: None, once=True
        )

        assert client.results == []
        assert client.fails == [(12, "unsupported stages: dns")]

    def test_all_sources_failed_fails_job(self, monkeypatch):
        def fake_stage(*args, **kwargs):
            raise AllSourcesFailed("all sources failed: crtsh: down")

        monkeypatch.setattr(main, "run_subdomains_stage", fake_stage)
        client = FakeClient([job()])

        main.run_forever(
            client, settings(), [], sleep=lambda _: None, once=True
        )

        assert client.results == []
        assert client.fails == [(12, "all sources failed: crtsh: down")]

    def test_unexpected_crash_fails_job(self, monkeypatch):
        def fake_stage(*args, **kwargs):
            raise RuntimeError("boom")

        monkeypatch.setattr(main, "run_subdomains_stage", fake_stage)
        client = FakeClient([job()])

        main.run_forever(
            client, settings(), [], sleep=lambda _: None, once=True
        )

        assert client.fails == [(12, "RuntimeError: boom")]

    def test_claim_error_with_once_returns(self):
        client = FakeClient([ApiError("down")])
        sleeps = []

        main.run_forever(
            client, settings(), [], sleep=sleeps.append, once=True
        )

        assert sleeps == []

    def test_claim_error_backs_off_then_polls(self):
        client = FakeClient([ApiError("down"), None])
        sleeps = []

        main.run_forever(
            client,
            settings(error_backoff_seconds=5.0, poll_interval=1.0),
            [],
            sleep=sleeps.append,
            should_stop=lambda: len(sleeps) >= 2,
        )

        assert sleeps == [5.0, 1.0]
