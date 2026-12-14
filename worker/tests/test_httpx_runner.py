import json
from types import SimpleNamespace

import pytest

from httpx_runner import (
    HttpxError,
    HttpxRunner,
    build_args,
    parse_httpx_output,
)


def line(**overrides):
    data = {
        "input": "www.example.com",
        "url": "https://www.example.com/",
        "port": "443",
        "status_code": 200,
        "title": "Example",
        "tech": ["nginx", "React"],
        "header": {"content-type": ["text/html"], "server": ["nginx"]},
        "favicon": "1160094725",
        "hash": {"body_md5": "abc123"},
    }
    data.update(overrides)
    return json.dumps(data)


class TestParseHttpxOutput:
    def test_parses_one_service(self):
        services, malformed = parse_httpx_output(line())

        assert malformed == 0
        service = services[("www.example.com", 443)]
        assert service.hostname == "www.example.com"
        assert service.port == 443
        assert service.scheme == "https"
        assert service.url == "https://www.example.com/"
        assert service.status_code == 200
        assert service.title == "Example"
        assert service.tech == ["nginx", "React"]
        assert service.headers == {
            "content-type": "text/html",
            "server": "nginx",
        }
        assert service.favicon == "1160094725"
        assert service.body_hash == "abc123"

    def test_final_url_is_kept_only_when_it_differs(self):
        same, _ = parse_httpx_output(line(final_url="https://www.example.com/"))
        assert same[("www.example.com", 443)].final_url is None

        moved, _ = parse_httpx_output(
            line(final_url="https://www.example.com/home")
        )
        assert (
            moved[("www.example.com", 443)].final_url
            == "https://www.example.com/home"
        )

    def test_final_url_accepts_a_one_element_list(self):
        services, _ = parse_httpx_output(
            line(final_url=["https://www.example.com/home"])
        )
        assert (
            services[("www.example.com", 443)].final_url
            == "https://www.example.com/home"
        )

    def test_uses_port_from_url_when_missing(self):
        services, _ = parse_httpx_output(
            line(input="example.com", url="http://example.com/", port=None)
        )
        assert ("example.com", 80) in services
        assert services[("example.com", 80)].scheme == "http"

    def test_malformed_lines_are_counted_not_fatal(self):
        stdout = "\n".join(
            [
                line(),
                "not json",
                json.dumps(["a", "list"]),
                json.dumps({"input": "x.example.com"}),
                line(input="api.example.com", url="https://api.example.com/"),
            ]
        )

        services, malformed = parse_httpx_output(stdout)

        assert malformed == 3
        assert set(services) == {
            ("www.example.com", 443),
            ("api.example.com", 443),
        }

    def test_later_line_wins_for_same_host_and_port(self):
        stdout = "\n".join([line(status_code=500), line(status_code=200)])

        services, _ = parse_httpx_output(stdout)

        assert services[("www.example.com", 443)].status_code == 200

    def test_plain_string_hash_is_accepted(self):
        services, _ = parse_httpx_output(line(hash="deadbeef"))
        assert services[("www.example.com", 443)].body_hash == "deadbeef"

    def test_content_length_comes_from_json_or_header(self):
        from_json, _ = parse_httpx_output(line(content_length=4096))
        assert from_json[("www.example.com", 443)].content_length == 4096

        from_header, _ = parse_httpx_output(
            line(header={"content-length": ["2048"]})
        )
        assert from_header[("www.example.com", 443)].content_length == 2048

        missing, _ = parse_httpx_output(line(content_length="nope"))
        assert missing[("www.example.com", 443)].content_length is None

    def test_unfollowed_redirect_uses_the_location_header(self):
        services, _ = parse_httpx_output(
            line(
                status_code=302,
                final_url=None,
                header={"location": ["https://idp.evil.test/login"]},
            )
        )

        assert (
            services[("www.example.com", 443)].final_url
            == "https://idp.evil.test/login"
        )

    def test_relative_redirect_is_resolved(self):
        services, _ = parse_httpx_output(
            line(header={"location": ["/home"]})
        )

        assert (
            services[("www.example.com", 443)].final_url
            == "https://www.example.com/home"
        )

    def test_location_is_used_when_final_url_points_at_the_original(self):
        services, _ = parse_httpx_output(
            line(
                status_code=302,
                final_url="https://www.example.com/",
                header={"location": ["https://idp.evil.test/login"]},
            )
        )

        assert (
            services[("www.example.com", 443)].final_url
            == "https://idp.evil.test/login"
        )

    def test_port_convention_wins_when_both_schemes_answer(self):
        stdout = "\n".join(
            [
                line(url="https://www.example.com/", port="80"),
                line(url="http://www.example.com/", port="80"),
                line(url="http://www.example.com/", port="443"),
                line(url="https://www.example.com/", port="443"),
            ]
        )

        services, _ = parse_httpx_output(stdout)

        assert services[("www.example.com", 80)].scheme == "http"
        assert services[("www.example.com", 443)].scheme == "https"

    def test_same_scheme_keeps_the_later_line(self):
        stdout = "\n".join(
            [
                line(status_code=503),
                line(status_code=200),
            ]
        )

        services, _ = parse_httpx_output(stdout)
        assert services[("www.example.com", 443)].status_code == 200


class TestBuildArgs:
    def test_ports_and_limits_are_passed(self, tmp_path):
        args = build_args(
            binary="C:/tools/httpx.exe",
            input_path=tmp_path / "hosts.txt",
            ports=[80, 443, 8080],
            threads=25,
            rate_limit=50,
            timeout=8,
        )

        assert args[0] == "C:/tools/httpx.exe"
        assert args[args.index("-ports") + 1] == "80,443,8080"
        assert args[args.index("-t") + 1] == "25"
        assert args[args.index("-rl") + 1] == "50"
        assert args[args.index("-timeout") + 1] == "8"
        assert "-json" in args
        assert "-hash" in args
        assert "-fhr" in args
        assert "-follow-redirects" not in args
        assert args[args.index("-max-redirects") + 1] == "5"
        assert args[args.index("-rstr") + 1] == "65536"
        assert "-tls-grab" not in args

    def test_tls_grab_flag_appended_when_enabled(self, tmp_path):
        args = build_args(
            binary="httpx",
            input_path=tmp_path / "hosts.txt",
            ports=[443],
            threads=25,
            rate_limit=50,
            timeout=8,
            tls_grab=True,
        )

        assert args[-1] == "-tls-grab"


# Fixture shape verified against httpx/tlsx source (2026 spike): the leaf
# cert is inlined under "tls" with subject_an SANs and fingerprint_hash.
TLS_LINE = line(
    tls={
        "host": "www.example.com",
        "port": "443",
        "probe_status": True,
        "tls_version": "tls13",
        "cipher": "TLS_AES_256_GCM_SHA384",
        "self_signed": False,
        "mismatched": True,
        "not_before": "2026-01-01T00:00:00Z",
        "not_after": "2027-01-01T00:00:00Z",
        "subject_dn": "CN=www.example.com, O=Example Inc",
        "subject_cn": "www.example.com",
        "subject_an": ["www.example.com", "*.example.com", "www.example.com"],
        "issuer_dn": "CN=Example CA, O=Example CA Inc",
        "fingerprint_hash": {"sha256": "AB" * 32, "sha1": "CD" * 20},
        "sni": "www.example.com",
    }
)


def test_tls_object_is_parsed():
    services, malformed = parse_httpx_output(TLS_LINE)

    assert malformed == 0
    tls = services[("www.example.com", 443)].tls
    assert tls is not None
    assert tls.subject_dn == "CN=www.example.com, O=Example Inc"
    assert tls.issuer_dn == "CN=Example CA, O=Example CA Inc"
    assert tls.sans == ["www.example.com", "*.example.com"]
    assert tls.not_before == "2026-01-01T00:00:00Z"
    assert tls.not_after == "2027-01-01T00:00:00Z"
    assert tls.fingerprint_sha256 == "ab" * 32
    assert tls.self_signed is False
    assert tls.mismatched is True


def test_tls_absent_or_failed_probe_yields_none():
    plain, _ = parse_httpx_output(line())
    assert plain[("www.example.com", 443)].tls is None

    failed, _ = parse_httpx_output(line(tls={"probe_status": False}))
    assert failed[("www.example.com", 443)].tls is None

    garbage, malformed = parse_httpx_output(line(tls="not-a-dict"))
    assert malformed == 0
    assert garbage[("www.example.com", 443)].tls is None


def version_result(returncode=0, stdout="", stderr=""):
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


def fake_popen(output_lines=(), returncode=0, terminate=False, calls=None):
    """Build a Popen double that writes JSONL to the stdout file it is given."""

    def popen(args, *, stdin, stdout, stderr, text):
        if calls is not None:
            calls.append(args)
            input_path = args[args.index("-l") + 1]
            with open(input_path, encoding="utf-8") as handle:
                calls.append(("input", handle.read()))
        for item in output_lines:
            stdout.write(item + "\n")
        proc = SimpleNamespace(returncode=returncode, terminated=False)

        def mark_terminate():
            proc.terminated = True

        proc.terminate = mark_terminate
        proc.kill = mark_terminate
        proc.wait = lambda timeout=None: None
        proc.poll = lambda: None if terminate else returncode
        return proc

    return popen


def runner(**kwargs):
    kwargs.setdefault(
        "version_runner",
        lambda args, **rest: version_result(stdout="httpx v1.7.0\n"),
    )
    return HttpxRunner(**kwargs)


class TestVerify:
    def test_accepts_projectdiscovery_version(self):
        assert runner().verify() == "httpx v1.7.0"

    def test_accepts_full_name(self):
        r = runner(
            version_runner=lambda args, **rest: version_result(
                stdout="ProjectDiscovery's HTTPX v1.7.0\n"
            )
        )
        assert "ProjectDiscovery" in r.verify()

    def test_rejects_an_old_version(self):
        r = runner(
            version_runner=lambda args, **rest: version_result(
                stdout="httpx v1.3.0\n"
            )
        )

        with pytest.raises(HttpxError, match="too old"):
            r.verify()

    def test_rejects_python_httpx(self):
        r = runner(
            version_runner=lambda args, **rest: version_result(
                returncode=2, stderr="Error: No such option: -version\n"
            )
        )

        with pytest.raises(HttpxError, match="not ProjectDiscovery httpx"):
            r.verify()

    def test_missing_binary_is_a_clear_error(self):
        def missing(args, **rest):
            raise FileNotFoundError(args[0])

        with pytest.raises(HttpxError, match="not installed"):
            runner(version_runner=missing).verify()


class TestEnumerate:
    def test_cleans_inputs_and_returns_services(self):
        calls = []
        r = runner(
            binary="C:/tools/httpx.exe",
            ports=[80, 443],
            popen=fake_popen([line()], calls=calls),
        )

        result = r.enumerate(
            [
                "WWW.Example.com",
                "www.example.com.",
                "evil.com",
                "not a host",
            ],
            "example.com",
        )

        assert result.hostnames == ["www.example.com"]
        assert result.out_of_domain == 1
        assert result.invalid_hostnames == 1
        assert set(result.services) == {("www.example.com", 443)}
        args = calls[0]
        assert args[args.index("-ports") + 1] == "80,443"
        assert calls[1] == ("input", "www.example.com\n")

    def test_empty_target_list_does_not_run_the_binary(self):
        calls = []
        r = runner(popen=fake_popen([line()], calls=calls))

        result = r.enumerate(["evil.com"], "example.com")

        assert result.hostnames == []
        assert result.services == {}
        assert calls == []

    def test_caps_the_host_list(self):
        calls = []
        hosts = [f"h{index}.example.com" for index in range(5)]
        r = runner(max_hosts=3, popen=fake_popen([], calls=calls))

        result = r.enumerate(hosts, "example.com")

        assert len(result.hostnames) == 3
        assert result.truncated_hosts == 2

    def test_nonzero_exit_is_an_error(self):
        r = runner(
            popen=fake_popen([line()], returncode=1),
        )

        with pytest.raises(HttpxError, match="exited 1"):
            r.enumerate(["www.example.com"], "example.com")

    def test_cancel_stops_the_child(self):
        holder = {}

        def popen(args, **kwargs):
            proc = SimpleNamespace(returncode=None, terminated=False)
            proc.terminate = lambda: setattr(proc, "terminated", True)
            proc.kill = proc.terminate
            proc.wait = lambda timeout=None: None
            proc.poll = lambda: None
            holder["proc"] = proc
            return proc

        r = runner(popen=popen, sleep=lambda _: None)

        with pytest.raises(HttpxError, match="cancelled"):
            r.enumerate(
                ["www.example.com"],
                "example.com",
                should_stop=lambda: True,
            )
        assert holder["proc"].terminated is True

    def test_runtime_ceiling_is_enforced(self):
        r = runner(
            popen=fake_popen([], terminate=True),
            max_runtime=0.0000001,
            sleep=lambda _: None,
        )

        with pytest.raises(HttpxError, match="exceeded"):
            r.enumerate(["www.example.com"], "example.com")
