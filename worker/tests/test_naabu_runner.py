import json
import subprocess
from pathlib import Path

import pytest

from naabu_runner import (
    NaabuError,
    NaabuRunner,
    build_args,
    parse_naabu_output,
)


def line(**fields) -> str:
    return json.dumps(fields)


class FakeProcess:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def make_runner(responses):
    calls = []

    def runner(args, **options):
        calls.append((args, options))
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return runner, calls


class TestParseNaabuOutput:
    def test_realistic_jsonl_shape(self):
        # Verified against naabu 2.8.0: {"ip","timestamp","port","protocol","tls"}
        records, cdn_ips, malformed = parse_naabu_output(
            "\n".join(
                [
                    line(ip="93.184.216.34", port=443, protocol="tcp", tls=False),
                    line(ip="93.184.216.34", port=80, protocol="tcp", tls=False),
                ]
            )
        )

        assert malformed == 0
        assert [(h.ip, h.port, h.protocol) for h in records] == [
            ("93.184.216.34", 443, "tcp"),
            ("93.184.216.34", 80, "tcp"),
        ]
        assert cdn_ips == set()
        assert all(h.is_cdn is False for h in records)

    def test_cdn_fields_mark_the_ip(self):
        records, cdn_ips, malformed = parse_naabu_output(
            line(ip="104.16.1.1", port=443, protocol="tcp", **{"cdn-name": "cloudflare"})
        )

        assert malformed == 0
        assert records[0].is_cdn is True
        assert cdn_ips == {"104.16.1.1"}

    def test_malformed_lines_are_skipped(self):
        records, _, malformed = parse_naabu_output(
            "\n".join(
                [
                    "not json",
                    line(ip="not-an-ip", port=443, protocol="tcp"),
                    line(ip="1.2.3.4", port=70000, protocol="tcp"),
                    line(ip="1.2.3.4", port=443, protocol="tcp"),
                ]
            )
        )

        assert malformed == 3
        assert [(h.ip, h.port) for h in records] == [("1.2.3.4", 443)]

    def test_duplicate_hits_merge(self):
        records, _, _ = parse_naabu_output(
            "\n".join(
                [
                    line(ip="1.2.3.4", port=443, protocol="tcp"),
                    line(ip="1.2.3.4", port=443, protocol="tcp", cdn="cloudflare"),
                ]
            )
        )

        assert len(records) == 1
        assert records[0].is_cdn is True


class TestBuildArgs:
    def test_connect_scan_top100_exact_flags(self):
        args = build_args(
            binary="naabu",
            profile="top100",
            scan_type="c",
            rate_limit=200,
            threads=25,
            timeout_ms=1000,
            retries=1,
            list_path="/tmp/ips.txt",
        )

        assert args == [
            "naabu",
            "-list",
            "/tmp/ips.txt",
            "-top-ports",
            "100",
            "-s",
            "c",
            "-c",
            "25",
            "-rate",
            "200",
            "-timeout",
            "1000ms",
            "-retries",
            "1",
            "-cdn",
            "-exclude-cdn",
            "-json",
            "-silent",
            "-nc",
            "-duc",
        ]

    def test_profiles_map_to_top_ports(self):
        base = dict(
            binary="naabu", scan_type="connect", rate_limit=200, threads=25,
            timeout_ms=1000, retries=1, list_path="ips.txt",
        )
        assert build_args(profile="top1000", **base)[4] == "1000"
        assert build_args(profile="full", **base)[4] == "full"
        # Unknown profiles fall back to the conservative default.
        assert build_args(profile="bogus", **base)[4] == "100"

    def test_syn_spelling_normalizes(self):
        args = build_args(
            binary="naabu", profile="top100", scan_type="syn", rate_limit=200,
            threads=25, timeout_ms=1000, retries=1, list_path="ips.txt",
        )
        assert args[args.index("-s") + 1] == "s"


class TestNaabuRunner:
    def test_scan_writes_ip_list_file_and_parses(self, tmp_path):
        runner_fn, calls = make_runner(
            [
                FakeProcess(
                    stdout=line(ip="1.2.3.4", port=443, protocol="tcp")
                    + "\n"
                    + line(ip="1.2.3.4", port=22, protocol="tcp", cdn="akamai")
                )
            ]
        )
        runner = NaabuRunner(runner=runner_fn)

        result = runner.scan(["1.2.3.4", "1.2.3.4", "not-an-ip", "5.6.7.8"])

        args, options = calls[0]
        list_path = args[args.index("-list") + 1]
        assert Path(list_path).name == "ips.txt"
        # Unique IPs once, canonical order of first appearance.
        assert result.ips == ["1.2.3.4", "5.6.7.8"]
        assert result.invalid_ips == 1
        assert result.completed is True
        assert {(h.port, h.is_cdn) for h in result.hits} == {(443, False), (22, True)}
        assert result.cdn_ips == {"1.2.3.4"}
        assert options["timeout"] == runner.max_runtime

    def test_scan_truncates_past_max_ips(self):
        runner_fn, _ = make_runner([FakeProcess(stdout="")])
        runner = NaabuRunner(runner=runner_fn, max_ips=2)

        result = runner.scan(["1.1.1.1", "2.2.2.2", "3.3.3.3"])

        assert result.ips == ["1.1.1.1", "2.2.2.2"]
        assert result.truncated_ips == 1

    def test_no_valid_ips_never_runs_subprocess(self):
        runner_fn, calls = make_runner([])
        runner = NaabuRunner(runner=runner_fn)

        result = runner.scan(["bad", "-evil.com"])

        assert calls == []
        assert result.ips == []
        assert result.completed is True

    def test_timeout_returns_partial_hits_incomplete(self):
        exc = subprocess.TimeoutExpired(
            cmd="naabu",
            timeout=5,
            output=line(ip="1.2.3.4", port=443, protocol="tcp"),
        )
        runner_fn, _ = make_runner([exc])
        runner = NaabuRunner(runner=runner_fn)

        result = runner.scan(["1.2.3.4"])

        assert result.completed is False
        assert [h.port for h in result.hits] == [443]

    def test_nonzero_exit_raises_with_stderr(self):
        runner_fn, _ = make_runner([FakeProcess(returncode=2, stderr="bad flag")])
        runner = NaabuRunner(runner=runner_fn)

        with pytest.raises(NaabuError, match="exited 2: bad flag"):
            runner.scan(["1.2.3.4"])

    def test_missing_binary_raises_clear_error(self):
        runner_fn, _ = make_runner([FileNotFoundError("naabu")])
        runner = NaabuRunner(runner=runner_fn)

        with pytest.raises(NaabuError, match="not installed"):
            runner.scan(["1.2.3.4"])

    def test_all_garbage_output_raises(self):
        runner_fn, _ = make_runner([FakeProcess(stdout="not json\n")])
        runner = NaabuRunner(runner=runner_fn)

        with pytest.raises(NaabuError, match="could not be parsed"):
            runner.scan(["1.2.3.4"])


class TestVerify:
    def test_version_output_accepted(self):
        runner_fn, calls = make_runner(
            [FakeProcess(stdout="[INF] Current Version: 2.8.0\n")]
        )
        runner = NaabuRunner(runner=runner_fn)

        assert "2.8.0" in runner.verify()
        assert calls[0][0] == ["naabu", "-version"]

    def test_wrong_binary_rejected(self):
        runner_fn, _ = make_runner([FakeProcess(stdout="some other tool 1.0\n")])
        runner = NaabuRunner(runner=runner_fn)

        with pytest.raises(NaabuError, match="cannot verify"):
            runner.verify()
