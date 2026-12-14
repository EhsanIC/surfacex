import json

from dnsx import DnsxRunner, DnsxError
from stages.dns import run


class FakeProcess:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def resolvers_file(tmp_path):
    path = tmp_path / "resolvers.txt"
    path.write_text("1.1.1.1\n", encoding="utf-8")
    return path


def runner_for(tmp_path, stdout="", *, returncode=0):
    calls = []

    def fake(args, **options):
        calls.append((args, options))
        return FakeProcess(returncode=returncode, stdout=stdout)

    return DnsxRunner(resolvers=str(resolvers_file(tmp_path)), runner=fake), calls


def test_resolved_and_missing_hosts_both_appear(tmp_path):
    stdout = json.dumps(
        {"host": "www.example.com", "a": ["1.2.3.4"], "cname": ["example.com"]}
    )
    runner, _ = runner_for(tmp_path, stdout)

    payload = run("example.com", ["www.example.com", "api.example.com"], runner)

    entries = {entry["hostname"]: entry for entry in payload["dns"]}
    assert entries["www.example.com"] == {
        "hostname": "www.example.com",
        "resolved": True,
        "dns_status": "resolved",
        "ips": ["1.2.3.4"],
        "cname": "example.com",
    }
    # Absent from dnsx output: inconclusive, not proof of NXDOMAIN.
    assert entries["api.example.com"] == {
        "hostname": "api.example.com",
        "resolved": False,
        "dns_status": "error",
        "ips": [],
        "cname": None,
    }
    assert payload["stages_ran"] == ["dns"]
    assert payload["raw"]["dns"]["status"] == "ok"
    assert payload["raw"]["dns"]["checked"] == 2
    assert payload["raw"]["dns"]["resolved"] == 1
    assert payload["raw"]["dns"]["unresolved"] == 1


def test_cname_only_host_is_resolved(tmp_path):
    stdout = json.dumps({"host": "www.example.com", "cname": ["example.com"]})
    runner, _ = runner_for(tmp_path, stdout)

    payload = run("example.com", ["www.example.com"], runner)

    assert payload["dns"][0]["resolved"] is True
    assert payload["dns"][0]["cname"] == "example.com"


def test_nxdomain_host_keeps_its_status(tmp_path):
    stdout = json.dumps({"host": "gone.example.com", "status_code": "NXDOMAIN"})
    runner, _ = runner_for(tmp_path, stdout)

    payload = run("example.com", ["gone.example.com"], runner)

    assert payload["dns"] == [
        {
            "hostname": "gone.example.com",
            "resolved": False,
            "dns_status": "nxdomain",
            "ips": [],
            "cname": None,
        }
    ]
    assert payload["raw"]["dns"]["resolved"] == 0
    assert payload["raw"]["dns"]["nxdomain"] == 1
    assert payload["raw"]["dns"]["unresolved"] == 1


def test_empty_output_marks_every_host_unresolved(tmp_path):
    runner, _ = runner_for(tmp_path, "")

    payload = run("example.com", ["www.example.com", "api.example.com"], runner)

    assert [entry["resolved"] for entry in payload["dns"]] == [False, False]
    assert payload["raw"]["dns"]["resolved"] == 0
    assert payload["raw"]["dns"]["unresolved"] == 2


def test_no_hostnames_skips_dnsx(tmp_path):
    runner, calls = runner_for(tmp_path, "")

    payload = run("example.com", [], runner)

    assert calls == []
    assert payload["dns"] == []
    assert payload["raw"]["dns"]["checked"] == 0


def test_raw_reports_dropped_hostnames(tmp_path):
    runner, _ = runner_for(tmp_path, "")

    payload = run(
        "example.com", ["www.example.com", "bad host", "evil.com"], runner
    )

    assert payload["raw"]["dns"]["invalid_hostnames"] == 1
    assert payload["raw"]["dns"]["out_of_domain"] == 1
    assert [entry["hostname"] for entry in payload["dns"]] == ["www.example.com"]


def test_dnsx_error_returns_no_entries_and_an_error_summary(tmp_path):
    class FailingRunner:
        def resolve(self, hostnames, domain):
            raise DnsxError("dnsx exited 1")

    payload = run("example.com", ["www.example.com"], FailingRunner())

    assert payload["dns"] == []
    assert payload["raw"] == {
        "dns": {"status": "error", "error": "dnsx exited 1"}
    }
