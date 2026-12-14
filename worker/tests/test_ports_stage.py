from types import SimpleNamespace

from naabu_runner import NaabuError, NaabuRun, PortHit
from stages.ports import run


class FakeRunner:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.scanned = None

    def scan(self, ips):
        self.scanned = list(ips)
        if self.error is not None:
            raise self.error
        return self.result


def test_ok_payload_reports_checked_ips_and_open_ports():
    result = NaabuRun(
        ips=["1.2.3.4", "5.6.7.8"],
        hits=[
            PortHit(ip="1.2.3.4", port=443, protocol="tcp"),
            PortHit(ip="1.2.3.4", port=22, protocol="tcp", is_cdn=True),
        ],
        cdn_ips={"1.2.3.4"},
        invalid_ips=1,
        truncated_ips=2,
    )
    runner = FakeRunner(result=result)

    payload = run("example.com", ["1.2.3.4", "5.6.7.8"], "top100", runner)

    assert payload["stages_ran"] == ["ports"]
    assert payload["ports"] == [
        {"ip": "1.2.3.4", "port": 443, "protocol": "tcp", "is_cdn": True},
        {"ip": "1.2.3.4", "port": 22, "protocol": "tcp", "is_cdn": True},
    ]
    raw = payload["raw"]["ports"]
    assert raw["status"] == "ok"
    assert raw["completed"] is True
    assert raw["checked_ips"] == ["1.2.3.4", "5.6.7.8"]
    assert raw["checked"] == 2
    assert raw["open"] == 2
    assert raw["cdn_ips"] == ["1.2.3.4"]
    assert raw["invalid_ips"] == 1
    assert raw["truncated_ips"] == 2


def test_blocked_when_global_kill_switch_off():
    payload = run("example.com", ["1.2.3.4"], "top100", None, enabled=False)

    assert payload["ports"] == []
    raw = payload["raw"]["ports"]
    assert raw["status"] == "blocked"
    assert "PORTS_ENABLED=false" in raw["error"]
    assert raw["completed"] is False
    assert raw["checked_ips"] == []


def test_naabu_error_returns_error_summary():
    runner = FakeRunner(error=NaabuError("naabu is not installed or not on PATH"))

    payload = run("example.com", ["1.2.3.4"], "full", runner)

    assert payload["ports"] == []
    raw = payload["raw"]["ports"]
    assert raw["status"] == "error"
    assert raw["profile"] == "full"
    assert "not installed" in raw["error"]
    assert raw["checked_ips"] == []


def test_incomplete_run_is_reported_not_ok():
    result = NaabuRun(
        ips=["1.2.3.4"],
        hits=[PortHit(ip="1.2.3.4", port=443)],
        completed=False,
    )

    payload = run("example.com", ["1.2.3.4"], "top100", FakeRunner(result=result))

    raw = payload["raw"]["ports"]
    assert raw["status"] == "ok"
    assert raw["completed"] is False
    assert len(payload["ports"]) == 1


# --- main.process_job wiring -------------------------------------------------


class FakeClient:
    def __init__(self, targets=None):
        self.targets = targets or {"ips": [], "profile": "top100"}
        self.posted = None
        self.failed = None
        self.ips_calls = 0

    def get_job_ips(self, job_id):
        self.ips_calls += 1
        return self.targets

    def get_job_hostnames(self, job_id):
        raise AssertionError("ports jobs must not fetch hostnames")

    def post_results(self, job_id, payload):
        self.posted = (job_id, payload)
        return {"status": "ok"}

    def post_fail(self, job_id, error):
        self.failed = (job_id, error)


def ports_settings(**overrides):
    values = {
        "ports_enabled": True,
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


def test_process_job_blocked_never_fetches_targets():
    import main as worker_main

    client = FakeClient()
    job = {"id": 7, "domain": "example.com", "stages": ["ports"]}

    worker_main.process_job(
        client, job, ports_settings(ports_enabled=False), sources=[]
    )

    assert client.ips_calls == 0
    assert client.failed is None
    job_id, payload = client.posted
    assert job_id == 7
    assert payload["raw"]["ports"]["status"] == "blocked"


def test_process_job_enabled_uses_api_targets_and_profile(monkeypatch):
    import main as worker_main

    captured = {}

    class FakeNaabuRunner:
        def __init__(self, **kwargs):
            captured.update(kwargs)
            self.profile = kwargs["profile"]

        def scan(self, ips):
            captured["scanned"] = list(ips)
            return NaabuRun(
                ips=list(ips),
                hits=[PortHit(ip=ips[0], port=443)] if ips else [],
            )

    monkeypatch.setattr(worker_main, "NaabuRunner", FakeNaabuRunner)
    client = FakeClient(targets={"ips": ["9.9.9.9"], "profile": "top1000"})
    job = {"id": 8, "domain": "example.com", "stages": ["ports"]}

    worker_main.process_job(client, job, ports_settings(), sources=[])

    assert captured["profile"] == "top1000"
    assert captured["scanned"] == ["9.9.9.9"]
    _job_id, payload = client.posted
    assert payload["raw"]["ports"]["profile"] == "top1000"
    assert payload["ports"] == [
        {"ip": "9.9.9.9", "port": 443, "protocol": "tcp", "is_cdn": False}
    ]
