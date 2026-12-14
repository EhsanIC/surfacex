import logging
import random

import pytest
import requests

from client import ApiClient, ApiError, Conflict, NotFound


class FakeResponse:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make_client(responses, **kwargs):
    session = FakeSession(responses)
    sleeps = []
    client = ApiClient(
        "https://api.surfacex.test",
        "secret-token",
        timeout=10,
        retry_attempts=3,
        retry_max_seconds=30,
        sleep=sleeps.append,
        rng=random.Random(0),
        session=session,
        **kwargs,
    )
    return client, session, sleeps


class TestApiClient:
    def test_sends_worker_token(self):
        client, session, _ = make_client([FakeResponse(204)])

        client.next_job()

        method, url, kwargs = session.calls[0]
        assert method == "GET"
        assert url == "https://api.surfacex.test/worker/jobs/next"
        assert kwargs["headers"] == {"x-worker-token": "secret-token"}

    def test_204_means_no_job(self):
        client, _, _ = make_client([FakeResponse(204)])

        assert client.next_job() is None

    def test_200_returns_job(self):
        job = {"id": 7, "domain": "example.com", "stages": ["subdomains"]}
        client, _, _ = make_client([FakeResponse(200, job)])

        assert client.next_job() == job

    def test_retries_on_5xx_and_succeeds(self):
        client, session, sleeps = make_client(
            [FakeResponse(500), FakeResponse(200, {"ok": True})]
        )

        assert client.next_job() == {"ok": True}
        assert len(session.calls) == 2
        assert len(sleeps) == 1
        assert 1.0 <= sleeps[0] <= 1.5

    def test_retries_connection_errors(self):
        client, session, sleeps = make_client(
            [requests.ConnectionError("boom"), FakeResponse(200, {"ok": True})]
        )

        assert client.next_job() == {"ok": True}
        assert len(session.calls) == 2
        assert len(sleeps) == 1

    def test_gives_up_after_attempts(self):
        client, session, _ = make_client(
            [FakeResponse(500), FakeResponse(500), FakeResponse(500)]
        )

        with pytest.raises(ApiError, match="HTTP 500"):
            client.next_job()
        assert len(session.calls) == 3

    def test_401_is_not_retried(self):
        client, session, sleeps = make_client([FakeResponse(401)])

        with pytest.raises(ApiError, match="401"):
            client.next_job()
        assert len(session.calls) == 1
        assert sleeps == []

    def test_400_is_not_retried(self):
        client, session, _ = make_client([FakeResponse(400)])

        with pytest.raises(ApiError, match="HTTP 400"):
            client.next_job()
        assert len(session.calls) == 1

    def test_honors_retry_after(self):
        client, _, sleeps = make_client(
            [
                FakeResponse(429, headers={"Retry-After": "1.5"}),
                FakeResponse(200, {"ok": True}),
            ]
        )

        assert client.next_job() == {"ok": True}
        assert sleeps == [1.5]

    def test_caps_retry_after(self):
        client, _, sleeps = make_client(
            [
                FakeResponse(429, headers={"Retry-After": "999"}),
                FakeResponse(200, {"ok": True}),
            ]
        )

        client.next_job()
        assert sleeps == [30]

    def test_results_conflict_is_logged_and_ignored(self, caplog):
        client, session, _ = make_client([FakeResponse(409)])

        with caplog.at_level(logging.WARNING):
            assert client.post_results(9, {"subdomains": []}) == {}

        assert len(session.calls) == 1
        assert "no longer running" in caplog.text
        assert "secret-token" not in caplog.text

    def test_fail_not_found_is_ignored(self, caplog):
        client, session, _ = make_client([FakeResponse(404)])

        with caplog.at_level(logging.WARNING):
            client.post_fail(9, "boom")

        assert len(session.calls) == 1
        assert "no longer running" in caplog.text

    def test_fail_truncates_error(self):
        client, session, _ = make_client([FakeResponse(200, {"status": "failed"})])

        client.post_fail(9, "x" * 5000)

        _, _, kwargs = session.calls[0]
        assert kwargs["json"] == {"error": "x" * 2000}

    def test_conflict_exception_is_distinct(self):
        client, _, _ = make_client([FakeResponse(409)])

        with pytest.raises(Conflict):
            client.next_job()

    def test_not_found_exception_is_distinct(self):
        client, _, _ = make_client([FakeResponse(404)])

        with pytest.raises(NotFound):
            client.next_job()

    def test_get_job_hostnames_returns_the_list(self):
        client, session, _ = make_client(
            [FakeResponse(200, {"hostnames": ["www.example.com"]})]
        )

        assert client.get_job_hostnames(9) == ["www.example.com"]
        method, url, _ = session.calls[0]
        assert method == "GET"
        assert url == "https://api.surfacex.test/worker/jobs/9/hostnames"

    def test_get_job_hostnames_missing_key_is_empty(self):
        client, _, _ = make_client([FakeResponse(200, {})])

        assert client.get_job_hostnames(9) == []

    def test_heartbeat_posts_worker_id_to_the_lease_endpoint(self):
        payload = {"status": "ok", "lease_expires_at": "2030-01-01T00:00:00Z"}
        client, session, _ = make_client([FakeResponse(200, payload)])

        assert client.heartbeat(9, "worker-abc") == payload

        method, url, kwargs = session.calls[0]
        assert method == "POST"
        assert url == "https://api.surfacex.test/worker/jobs/9/heartbeat"
        assert kwargs["json"] == {"worker_id": "worker-abc"}
        assert kwargs["headers"] == {"x-worker-token": "secret-token"}

    def test_heartbeat_conflict_propagates(self):
        # 409 = the job was reclaimed by another worker.
        client, _, _ = make_client([FakeResponse(409)])

        with pytest.raises(Conflict):
            client.heartbeat(9, "worker-abc")

    def test_heartbeat_not_found_propagates(self):
        client, _, _ = make_client([FakeResponse(404)])

        with pytest.raises(NotFound):
            client.heartbeat(9, "worker-abc")
