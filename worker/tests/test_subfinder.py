import subprocess

import pytest

from sources.base import SourceError
from sources.subfinder import DEFAULT_ARGS, SubfinderSource


class FakeProcess:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def make_source(responses, **kwargs):
    calls = []
    responses = list(responses)

    def runner(args, **options):
        calls.append((args, options))
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return SubfinderSource(runner=runner, **kwargs), calls


def test_reads_stdout_and_filters():
    source, _ = make_source(
        [
            FakeProcess(
                stdout=(
                    "www.example.com\n"
                    "*.api.example.com\n"
                    "other-site.net\n"
                    "bad host\n"
                )
            )
        ]
    )

    result = source.fetch("example.com", timeout=60)

    assert result.hosts == ["api.example.com", "www.example.com"]
    assert result.dropped == 2


def test_builds_an_exact_argument_list():
    source, calls = make_source([FakeProcess(stdout="www.example.com\n")])

    source.fetch("example.com", timeout=60)

    args, options = calls[0]
    assert args == ["subfinder", "-d", "example.com", *DEFAULT_ARGS]
    assert options["capture_output"] is True
    assert options["text"] is True
    assert options["timeout"] == 90


def test_uses_configured_binary_and_timeout():
    source, calls = make_source(
        [FakeProcess(stdout="")],
        binary=r"C:\tools\subfinder\subfinder.exe",
        timeout_seconds=42,
    )

    source.fetch("example.com", timeout=60)

    args, options = calls[0]
    assert args[0] == r"C:\tools\subfinder\subfinder.exe"
    assert options["timeout"] == 42


def test_missing_binary_is_a_source_error():
    source, calls = make_source([FileNotFoundError("not found")])

    with pytest.raises(SourceError, match="not installed or not on PATH"):
        source.fetch("example.com", timeout=60)

    assert len(calls) == 1


def test_timeout_is_a_source_error():
    source, _ = make_source(
        [subprocess.TimeoutExpired(["subfinder"], 90)]
    )

    with pytest.raises(SourceError, match="timed out after 90s"):
        source.fetch("example.com", timeout=60)


def test_non_zero_exit_includes_last_stderr():
    source, _ = make_source(
        [FakeProcess(returncode=2, stderr="x" * 300 + " provider failed")]
    )

    with pytest.raises(SourceError, match="exited 2") as excinfo:
        source.fetch("example.com", timeout=60)

    message = str(excinfo.value)
    assert message.endswith("provider failed")
    assert len(message) < 260


def test_rejects_option_like_domain_without_running():
    source, calls = make_source([])

    with pytest.raises(SourceError, match="invalid domain"):
        source.fetch("-evil.com", timeout=60)

    assert calls == []


def test_bad_hostnames_are_counted_as_dropped():
    source, _ = make_source(
        [FakeProcess(stdout="bad host\nother-site.net\n")]
    )

    result = source.fetch("example.com", timeout=60)

    assert result.hosts == []
    assert result.dropped == 2
