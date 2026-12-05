"""subfinder source: local binary, argument list only, hard timeout."""

import subprocess

from cleaning import filter_hosts, normalize_hostname
from .base import FetchResult, SourceError

NAME = "subfinder"
DEFAULT_ARGS = (
    "-all",
    "-silent",
    "-t",
    "10",
    "-timeout",
    "15",
    "-max-time",
    "1",
    "-rl",
    "8",
)


class SubfinderSource:
    name = NAME

    def __init__(
        self,
        binary: str = "subfinder",
        *,
        timeout_seconds: float = 90.0,
        runner=subprocess.run,
    ) -> None:
        self.binary = binary
        self.timeout_seconds = timeout_seconds
        self._run = runner

    def fetch(self, domain: str, *, timeout: float) -> FetchResult:
        normalized = normalize_hostname(domain)
        if normalized is None:
            raise SourceError(f"invalid domain {domain!r}")

        args = [self.binary, "-d", normalized, *DEFAULT_ARGS]
        try:
            proc = self._run(
                args,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
        except FileNotFoundError as exc:
            raise SourceError(
                "subfinder is not installed or not on PATH"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise SourceError(
                f"subfinder timed out after {self.timeout_seconds:g}s"
            ) from exc

        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()[-200:]
            detail = f": {stderr}" if stderr else ""
            raise SourceError(
                f"subfinder exited {proc.returncode}{detail}"
            )

        kept, dropped = filter_hosts(
            (proc.stdout or "").splitlines(), normalized
        )
        return FetchResult(hosts=kept, dropped=dropped)
