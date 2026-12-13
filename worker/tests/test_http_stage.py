from httpx_runner import HttpService, HttpxError, HttpxRun

from stages.http import run


class FakeRunner:
    ports = [80, 443]

    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = []

    def enumerate(self, hostnames, domain, *, should_stop=None):
        self.calls.append((hostnames, domain, should_stop))
        if self.error is not None:
            raise self.error
        return self.result


def service(hostname="www.example.com", port=443, **overrides):
    values = {
        "hostname": hostname,
        "port": port,
        "scheme": "https",
        "url": f"https://{hostname}/",
        "status_code": 200,
        "title": "Example",
        "tech": ["nginx"],
        "headers": {"server": "nginx"},
        "favicon": "123",
        "body_hash": "abc",
    }
    values.update(overrides)
    return HttpService(**values)


class TestHttpStage:
    def test_builds_one_entry_per_service(self):
        result = HttpxRun(
            hostnames=["api.example.com", "www.example.com"],
            services={
                ("www.example.com", 443): service(),
                ("api.example.com", 80): service(
                    hostname="api.example.com",
                    port=80,
                    scheme="http",
                    url="http://api.example.com/",
                    final_url="https://api.example.com/",
                ),
            },
        )
        runner = FakeRunner(result=result)

        payload = run("example.com", ["www.example.com", "api.example.com"], runner)

        assert payload["stages_ran"] == ["http"]
        assert [item["hostname"] for item in payload["http"]] == [
            "api.example.com",
            "www.example.com",
        ]
        assert payload["http"][0]["final_url"] == "https://api.example.com/"
        raw = payload["raw"]["http"]
        assert raw["status"] == "ok"
        assert raw["completed"] is True
        assert raw["ports"] == [80, 443]
        assert raw["checked"] == 2
        assert raw["checked_hostnames"] == ["api.example.com", "www.example.com"]
        assert raw["responded"] == 2
        assert raw["no_response"] == 0

    def test_hosts_without_a_response_are_counted(self):
        result = HttpxRun(
            hostnames=["a.example.com", "b.example.com"],
            services={("a.example.com", 443): service(hostname="a.example.com")},
        )

        payload = run("example.com", result.hostnames, FakeRunner(result=result))

        assert len(payload["http"]) == 1
        assert payload["raw"]["http"]["no_response"] == 1

    def test_tool_error_completes_with_an_empty_result(self):
        runner = FakeRunner(error=HttpxError("httpx exited 1"))

        payload = run("example.com", ["www.example.com"], runner)

        assert payload["http"] == []
        assert payload["raw"]["http"]["status"] == "error"
        assert payload["raw"]["http"]["completed"] is False
        assert "httpx exited 1" in payload["raw"]["http"]["error"]

    def test_cancellation_callback_is_forwarded(self):
        result = HttpxRun(hostnames=[], services={})
        runner = FakeRunner(result=result)
        stop = lambda: False  # noqa: E731

        run("example.com", [], runner, should_stop=stop)

        assert runner.calls == [([], "example.com", stop)]
