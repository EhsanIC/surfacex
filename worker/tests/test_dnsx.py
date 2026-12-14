import json
import subprocess

import pytest

from dnsx import (
    DnsxError,
    DnsxRunner,
    build_args,
    parse_dnsx_output,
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
    responses = list(responses)

    def runner(args, **options):
        calls.append((args, options))
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return runner, calls


def resolvers_file(tmp_path):
    path = tmp_path / "resolvers.txt"
    path.write_text("1.1.1.1\n", encoding="utf-8")
    return path


def run(hostnames, domain, tmp_path, responses, **kwargs):
    runner, calls = make_runner(responses)
    dnsx = DnsxRunner(
        resolvers=str(resolvers_file(tmp_path)),
        runner=runner,
        **kwargs,
    )
    return dnsx.resolve(hostnames, domain), calls


class TestParseDnsxOutput:
    def test_a_only(self):
        records, malformed = parse_dnsx_output(
            line(host="www.example.com", a=["93.184.216.34"])
        )

        assert malformed == 0
        record = records["www.example.com"]
        assert record.ips == ["93.184.216.34"]
        assert record.cname is None
        assert record.resolved is True

    def test_aaaa_only(self):
        records, _ = parse_dnsx_output(
            line(host="www.example.com", aaaa=["2606:2800:220:1::1"])
        )

        assert records["www.example.com"].ips == ["2606:2800:220:1::1"]
        assert records["www.example.com"].resolved is True

    def test_cname_only_as_a_list(self):
        records, _ = parse_dnsx_output(
            line(host="www.example.com", cname=["example.com"])
        )

        record = records["www.example.com"]
        assert record.cname == "example.com"
        assert record.ips == []
        assert record.resolved is True

    def test_cname_as_a_string(self):
        records, _ = parse_dnsx_output(
            line(host="www.example.com", cname="example.com")
        )

        record = records["www.example.com"]
        assert record.cname == "example.com"
        assert record.ips == []
        assert record.resolved is True

    def test_line_without_answers_still_counts_as_resolved(self):
        records, _ = parse_dnsx_output(line(host="www.example.com"))

        assert records["www.example.com"].resolved is True
        assert records["www.example.com"].ips == []

    def test_multiple_ips_are_combined_and_deduped(self):
        records, _ = parse_dnsx_output(
            line(
                host="www.example.com",
                a=["1.2.3.4", "1.2.3.4", "5.6.7.8"],
                aaaa=["2606:2800:220:1::1"],
            )
        )

        assert records["www.example.com"].ips == [
            "1.2.3.4",
            "5.6.7.8",
            "2606:2800:220:1::1",
        ]

    def test_empty_output_is_no_records(self):
        records, malformed = parse_dnsx_output("")

        assert records == {}
        assert malformed == 0

    def test_malformed_line_is_skipped_not_fatal(self):
        stdout = "\n".join(
            [
                "not json",
                line(host="www.example.com", a=["1.2.3.4"]),
                "",
            ]
        )

        records, malformed = parse_dnsx_output(stdout)

        assert malformed == 1
        assert list(records) == ["www.example.com"]

    def test_line_without_a_usable_host_is_malformed(self):
        records, malformed = parse_dnsx_output(
            line(host="not a host", a=["1.2.3.4"])
        )

        assert records == {}
        assert malformed == 1

    def test_duplicate_host_lines_merge(self):
        stdout = "\n".join(
            [
                line(host="www.example.com", a=["1.2.3.4"]),
                line(host="WWW.example.com.", aaaa=["2606:2800:220:1::1"]),
            ]
        )

        records, _ = parse_dnsx_output(stdout)

        assert list(records) == ["www.example.com"]
        assert records["www.example.com"].ips == [
            "1.2.3.4",
            "2606:2800:220:1::1",
        ]

    def test_nxdomain_line_is_not_resolved(self):
        records, _ = parse_dnsx_output(
            line(host="gone.example.com", status_code="NXDOMAIN")
        )

        record = records["gone.example.com"]
        assert record.resolved is False
        assert record.dns_status == "nxdomain"
        assert record.ips == []

    def test_noerror_status_code_is_resolved(self):
        records, _ = parse_dnsx_output(
            line(host="www.example.com", status_code="NOERROR", a=["1.2.3.4"])
        )

        record = records["www.example.com"]
        assert record.resolved is True
        assert record.dns_status == "resolved"

    def test_servfail_status_code_is_an_inconclusive_error(self):
        records, _ = parse_dnsx_output(
            line(host="www.example.com", status_code="SERVFAIL")
        )

        record = records["www.example.com"]
        assert record.resolved is False
        assert record.dns_status == "error"

    def test_resolved_line_wins_over_nxdomain_duplicate(self):
        stdout = "\n".join(
            [
                line(host="www.example.com", status_code="NXDOMAIN"),
                line(host="www.example.com", a=["1.2.3.4"]),
            ]
        )

        records, _ = parse_dnsx_output(stdout)

        record = records["www.example.com"]
        assert record.resolved is True
        assert record.dns_status == "resolved"
        assert record.ips == ["1.2.3.4"]

    def test_invalid_ips_are_dropped(self):
        records, _ = parse_dnsx_output(
            line(host="www.example.com", a=["not-an-ip", "1.2.3.4"])
        )

        assert records["www.example.com"].ips == ["1.2.3.4"]


class TestBuildArgs:
    def test_exact_flags(self):
        args = build_args(
            binary="dnsx",
            resolvers="resolvers.txt",
            threads=100,
            rate_limit=200,
            retry=2,
        )

        assert args == [
            "dnsx",
            "-l",
            "-",
            "-a",
            "-aaaa",
            "-cname",
            "-resp",
            "-rcode",
            "noerror,nxdomain",
            "-json",
            "-silent",
            "-auto-wildcard",
            "-r",
            "resolvers.txt",
            "-t",
            "100",
            "-rl",
            "200",
            "-retry",
            "2",
        ]

    def test_never_domain_bruteforce_or_wildcard_dict(self):
        args = build_args(
            binary="dnsx",
            resolvers="resolvers.txt",
            threads=100,
            rate_limit=200,
        )

        assert "-d" not in args
        assert "-wd" not in args
        assert "-auto-wildcard" in args


class TestDnsxRunner:
    def test_runs_with_stdin_and_parses_records(self, tmp_path):
        result, calls = run(
            ["www.example.com"],
            "example.com",
            tmp_path,
            [FakeProcess(stdout=line(host="www.example.com", a=["1.2.3.4"]))],
        )

        args, options = calls[0]
        assert options["input"] == "www.example.com\n"
        assert options["capture_output"] is True
        assert options["text"] is True
        assert isinstance(args, list) and all(isinstance(arg, str) for arg in args)
        assert result.records["www.example.com"].ips == ["1.2.3.4"]
        assert result.hostnames == ["www.example.com"]

    def test_validates_and_scopes_hostnames_before_running(self, tmp_path):
        result, calls = run(
            [
                "www.example.com",
                "*.api.example.com",
                "WWW.example.com.",
                "bad host",
                "evil.com",
                "-evil.example.com",
            ],
            "example.com",
            tmp_path,
            [FakeProcess(stdout="")],
        )

        options = calls[0][1]
        assert options["input"] == "api.example.com\nwww.example.com\n"
        assert result.invalid_hostnames == 2
        assert result.out_of_domain == 1

    def test_no_valid_hostnames_never_runs_the_subprocess(self, tmp_path):
        result, calls = run(
            ["bad host", "evil.com"],
            "example.com",
            tmp_path,
            [],
        )

        assert calls == []
        assert result.hostnames == []
        assert result.records == {}

    def test_missing_resolvers_file_raises(self, tmp_path):
        dnsx = DnsxRunner(
            resolvers=str(tmp_path / "missing.txt"),
            runner=lambda *a, **k: None,
        )

        with pytest.raises(DnsxError, match="resolvers file not found"):
            dnsx.resolve(["www.example.com"], "example.com")

    def test_missing_binary_has_a_clear_error(self, tmp_path):
        with pytest.raises(DnsxError, match="not installed"):
            run(
                ["www.example.com"],
                "example.com",
                tmp_path,
                [FileNotFoundError("dnsx")],
            )

    def test_timeout_has_a_clear_error(self, tmp_path):
        with pytest.raises(DnsxError, match="timed out"):
            run(
                ["www.example.com"],
                "example.com",
                tmp_path,
                [subprocess.TimeoutExpired(cmd="dnsx", timeout=5)],
                timeout=5,
            )

    def test_non_zero_exit_includes_stderr(self, tmp_path):
        with pytest.raises(DnsxError, match="exited 2: bad resolver"):
            run(
                ["www.example.com"],
                "example.com",
                tmp_path,
                [FakeProcess(returncode=2, stderr="bad resolver")],
            )

    def test_unparseable_output_is_an_error(self, tmp_path):
        with pytest.raises(DnsxError, match="could not be parsed"):
            run(
                ["www.example.com"],
                "example.com",
                tmp_path,
                [FakeProcess(stdout="not json\n")],
            )

    def test_empty_output_is_not_an_error(self, tmp_path):
        result, _ = run(
            ["www.example.com"],
            "example.com",
            tmp_path,
            [FakeProcess(stdout="")],
        )

        assert result.records == {}

    def test_invalid_domain_raises(self, tmp_path):
        dnsx = DnsxRunner(
            resolvers=str(resolvers_file(tmp_path)),
            runner=lambda *a, **k: None,
        )

        with pytest.raises(DnsxError, match="invalid domain"):
            dnsx.resolve(["www.example.com"], "not a domain")

    def test_retry_and_timeout_are_configurable(self, tmp_path):
        _, calls = run(
            ["www.example.com"],
            "example.com",
            tmp_path,
            [FakeProcess(stdout="")],
            retry=5,
            timeout=42,
        )

        args, options = calls[0]
        assert args[args.index("-retry") + 1] == "5"
        assert options["timeout"] == 42
