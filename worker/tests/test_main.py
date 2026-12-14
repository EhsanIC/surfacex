import threading
import time
from types import SimpleNamespace

import pytest

import main
from client import ApiError, Conflict
from stages.subdomains import AllSourcesFailed


class FakeClient:
    def __init__(self, jobs, hostnames=None):
        self.jobs = list(jobs)
        self.hostnames = list(hostnames or [])
        self.hostname_calls = []
        self.results = []
        self.fails = []
        self.heartbeats = []

    def next_job(self):
        if not self.jobs:
            return None
        item = self.jobs.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def get_job_hostnames(self, job_id):
        self.hostname_calls.append(job_id)
        return list(self.hostnames)

    def post_results(self, job_id, payload):
        self.results.append((job_id, payload))
        return {"status": "ok"}

    def post_fail(self, job_id, error):
        self.fails.append((job_id, error))

    def heartbeat(self, job_id, worker_id):
        self.heartbeats.append((job_id, worker_id))
        return {"status": "ok"}


class FakeRunner:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


def settings(**overrides):
    values = {
        "source_timeout": 5.0,
        "source_delay": 0.0,
        "error_backoff_seconds": 5.0,
        "poll_interval": 1.0,
        "job_heartbeat_interval": 60.0,
        "dnsx_bin": "dnsx",
        "dnsx_threads": 100,
        "dnsx_rate_limit": 200,
        "dnsx_retry": 2,
        "dnsx_resolvers": "/tmp/resolvers.txt",
        "dnsx_timeout": 30.0,
        "httpx_bin": "httpx",
        "httpx_enabled": True,
        "httpx_tls_grab": True,
        "httpx_min_version": "1.6.0",
        "httpx_ports": [80, 443],
        "httpx_threads": 50,
        "httpx_rate_limit": 150,
        "httpx_timeout": 10,
        "httpx_max_runtime": 1800.0,
        "httpx_max_hosts": 5000,
        "httpx_max_redirects": 5,
        "httpx_response_read_bytes": 65536,
        "ports_enabled": False,
        "naabu_bin": "naabu",
        "naabu_scan_type": "c",
        "naabu_rate_limit": 200,
        "naabu_threads": 25,
        "naabu_timeout_ms": 1000,
        "naabu_retries": 1,
        "naabu_max_runtime": 1800.0,
        "naabu_max_ips": 5000,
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


def dns_payload():
    return {
        "stages_ran": ["dns"],
        "dns": [
            {"hostname": "www.example.com", "resolved": True, "ips": ["1.2.3.4"]}
        ],
        "raw": {"dns": {"status": "ok", "checked": 1, "resolved": 1}},
    }


def dns_error_payload():
    return {
        "stages_ran": ["dns"],
        "dns": [],
        "raw": {"dns": {"status": "error", "error": "dnsx exited 1"}},
    }


def http_payload():
    return {
        "stages_ran": ["http"],
        "http": [
            {
                "hostname": "www.example.com",
                "port": 443,
                "scheme": "https",
                "url": "https://www.example.com/",
                "status_code": 200,
            }
        ],
        "raw": {"http": {"status": "ok", "checked": 2, "responded": 1}},
    }


def http_error_payload():
    return {
        "stages_ran": ["http"],
        "http": [],
        "raw": {"http": {"status": "error", "error": "httpx exited 1"}},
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
        client = FakeClient([job(stages=["nuclei"])])

        main.run_forever(
            client, settings(), [], sleep=lambda _: None, once=True
        )

        assert client.results == []
        assert client.fails == [(12, "unsupported stages: nuclei")]

    def test_multiple_stages_fail_without_running_either(self, monkeypatch):
        def fake_stage(*args, **kwargs):
            raise AssertionError("stage must not run")

        monkeypatch.setattr(main, "run_subdomains_stage", fake_stage)
        monkeypatch.setattr(main, "run_dns_stage", fake_stage)
        client = FakeClient([job(stages=["subdomains", "dns"])])

        main.run_forever(
            client, settings(), [], sleep=lambda _: None, once=True
        )

        assert client.fails == [(12, "unsupported stages: subdomains, dns")]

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


class TestDnsJob:
    def test_dns_job_fetches_hostnames_and_posts_results(self, monkeypatch):
        calls = []

        def fake_stage(domain, hostnames, runner):
            calls.append((domain, hostnames, runner))
            return dns_payload()

        monkeypatch.setattr(main, "run_dns_stage", fake_stage)
        monkeypatch.setattr(main, "DnsxRunner", FakeRunner)
        client = FakeClient(
            [job(stages=["dns"])],
            hostnames=["www.example.com", "api.example.com"],
        )

        main.run_forever(
            client, settings(), [], sleep=lambda _: None, once=True
        )

        assert client.hostname_calls == [12]
        domain, hostnames, runner = calls[0]
        assert domain == "example.com"
        assert hostnames == ["www.example.com", "api.example.com"]
        assert runner.kwargs["binary"] == "dnsx"
        assert runner.kwargs["threads"] == 100
        assert runner.kwargs["rate_limit"] == 200
        assert runner.kwargs["retry"] == 2
        assert runner.kwargs["timeout"] == 30.0
        assert client.results == [(12, dns_payload())]
        assert client.fails == []

    def test_dns_error_still_completes_with_no_entries(self, monkeypatch):
        def fake_stage(domain, hostnames, runner):
            return dns_error_payload()

        monkeypatch.setattr(main, "run_dns_stage", fake_stage)
        monkeypatch.setattr(main, "DnsxRunner", FakeRunner)
        client = FakeClient([job(stages=["dns"])], hostnames=["www.example.com"])

        main.run_forever(
            client, settings(), [], sleep=lambda _: None, once=True
        )

        assert client.results == [(12, dns_error_payload())]
        assert client.fails == []


class TestHttpJob:
    def test_http_job_fetches_hostnames_and_posts_results(self, monkeypatch):
        calls = []

        def fake_stage(domain, hostnames, runner, **kwargs):
            calls.append((domain, hostnames, runner, kwargs))
            return http_payload()

        monkeypatch.setattr(main, "run_http_stage", fake_stage)
        monkeypatch.setattr(main, "HttpxRunner", FakeRunner)
        client = FakeClient(
            [job(stages=["http"])],
            hostnames=["www.example.com", "api.example.com"],
        )
        stop = lambda: False  # noqa: E731

        main.run_forever(
            client,
            settings(),
            [],
            sleep=lambda _: None,
            once=True,
            should_stop=stop,
        )

        assert client.hostname_calls == [12]
        domain, hostnames, runner, kwargs = calls[0]
        assert domain == "example.com"
        assert hostnames == ["www.example.com", "api.example.com"]
        assert kwargs["should_stop"] is stop
        assert runner.kwargs["binary"] == "httpx"
        assert runner.kwargs["min_version"] == "1.6.0"
        assert runner.kwargs["ports"] == [80, 443]
        assert runner.kwargs["threads"] == 50
        assert runner.kwargs["rate_limit"] == 150
        assert runner.kwargs["timeout"] == 10
        assert runner.kwargs["max_runtime"] == 1800.0
        assert runner.kwargs["max_hosts"] == 5000
        assert runner.kwargs["max_redirects"] == 5
        assert runner.kwargs["response_read_bytes"] == 65536
        assert client.results == [(12, http_payload())]
        assert client.fails == []

    def test_http_stage_kill_switch_fails_the_job(self, monkeypatch):
        def fake_stage(*args, **kwargs):
            raise AssertionError("the stage must not run when disabled")

        monkeypatch.setattr(main, "run_http_stage", fake_stage)
        client = FakeClient([job(stages=["http"])], hostnames=["www.example.com"])

        main.run_forever(
            client,
            settings(httpx_enabled=False),
            [],
            sleep=lambda _: None,
            once=True,
        )

        assert client.results == []
        assert client.fails == [
            (12, "HTTP stage is disabled on this worker (HTTPX_ENABLED=false)")
        ]

    def test_http_error_still_completes_with_no_entries(self, monkeypatch):
        def fake_stage(domain, hostnames, runner, **kwargs):
            return http_error_payload()

        monkeypatch.setattr(main, "run_http_stage", fake_stage)
        monkeypatch.setattr(main, "HttpxRunner", FakeRunner)
        client = FakeClient([job(stages=["http"])], hostnames=["www.example.com"])

        main.run_forever(
            client,
            settings(),
            [],
            sleep=lambda _: None,
            once=True,
        )

        assert client.results == [(12, http_error_payload())]
        assert client.fails == []


class TestHeartbeat:
    def test_loop_heartbeats_until_stopped(self):
        stop = threading.Event()
        calls = []

        class Client:
            def heartbeat(self, job_id, worker_id):
                calls.append((job_id, worker_id))
                if len(calls) >= 3:
                    stop.set()
                return {"status": "ok"}

        main._heartbeat_loop(Client(), 12, "worker-1", 0.01, stop)

        assert calls == [(12, "worker-1")] * 3

    def test_loop_stops_when_the_lease_is_lost(self):
        stop = threading.Event()
        calls = []

        class Client:
            def heartbeat(self, job_id, worker_id):
                calls.append((job_id, worker_id))
                raise Conflict("409")

        main._heartbeat_loop(Client(), 12, "worker-1", 0.01, stop)

        assert calls == [(12, "worker-1")]

    def test_loop_retries_after_a_transient_error(self):
        stop = threading.Event()
        calls = []

        class Client:
            def heartbeat(self, job_id, worker_id):
                calls.append((job_id, worker_id))
                if len(calls) == 1:
                    raise ApiError("POST /worker/jobs/12/heartbeat failed")
                stop.set()
                return {"status": "ok"}

        main._heartbeat_loop(Client(), 12, "worker-1", 0.01, stop)

        assert calls == [(12, "worker-1"), (12, "worker-1")]

    def test_process_job_heartbeats_while_the_stage_runs(self, monkeypatch):
        leased = {
            **job(),
            "worker_id": "worker-1",
            "heartbeat_interval_seconds": 0.01,
        }
        client = FakeClient([leased])

        def fake_stage(domain, sources, **kwargs):
            # Wait (deterministically) for the heartbeat thread to fire.
            deadline = time.monotonic() + 2.0
            while not client.heartbeats and time.monotonic() < deadline:
                time.sleep(0.005)
            return payload()

        monkeypatch.setattr(main, "run_subdomains_stage", fake_stage)

        main.run_forever(
            client,
            settings(job_heartbeat_interval=0.01),
            ["crtsh"],
            sleep=lambda _: None,
            once=True,
        )

        assert client.heartbeats[0] == (12, "worker-1")
        assert client.results == [(12, payload())]
        # The heartbeat stops with the job: no late renewals after posting.
        count = len(client.heartbeats)
        time.sleep(0.05)
        assert len(client.heartbeats) == count

    def test_heartbeat_seconds_alias_is_accepted(self, monkeypatch):
        from config import Settings

        monkeypatch.setenv("API_URL", "https://api.surfacex.test")
        monkeypatch.setenv("WORKER_TOKEN", "token")
        monkeypatch.delenv("JOB_HEARTBEAT_INTERVAL_SECONDS", raising=False)
        monkeypatch.setenv("JOB_HEARTBEAT_SECONDS", "15")

        assert Settings().job_heartbeat_interval == 15.0

    def test_heartbeat_interval_name_wins_over_alias(self, monkeypatch):
        from config import Settings

        monkeypatch.setenv("API_URL", "https://api.surfacex.test")
        monkeypatch.setenv("WORKER_TOKEN", "token")
        monkeypatch.setenv("JOB_HEARTBEAT_SECONDS", "15")
        monkeypatch.setenv("JOB_HEARTBEAT_INTERVAL_SECONDS", "20")

        assert Settings().job_heartbeat_interval == 20.0

    def test_process_job_without_a_worker_id_never_heartbeats(self, monkeypatch):
        def fake_stage(domain, sources, **kwargs):
            return payload()

        monkeypatch.setattr(main, "run_subdomains_stage", fake_stage)
        client = FakeClient([job()])

        main.run_forever(
            client,
            settings(job_heartbeat_interval=0.01),
            ["crtsh"],
            sleep=lambda _: None,
            once=True,
        )

        assert client.heartbeats == []
        assert client.results == [(12, payload())]
