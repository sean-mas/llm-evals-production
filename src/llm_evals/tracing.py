"""Tracing to the self-hosted Langfuse when it is configured and reachable; a no-op otherwise.

The assistant never depends on Langfuse being up: tests, CI and replay mode run without it.
"""

import os
from contextlib import contextmanager
from typing import Any

from llm_evals.config import localhost_service


class _NullObservation:
    def update(self, **_: Any) -> "_NullObservation":
        return self

    def score(self, **_: Any) -> None:
        pass

    def score_trace(self, **_: Any) -> None:
        pass

    trace_id = None


class Tracer:
    def __init__(self, enabled: bool | None = None):
        self.client = None
        if enabled is False or not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
            return
        try:
            from langfuse import Langfuse

            url = os.getenv("LANGFUSE_HOST", "http://localhost:3200")
            if not localhost_service(url):
                return
            client = Langfuse(base_url=url, timeout=3)
            if client.auth_check():
                self.client = client
        except Exception:  # noqa: BLE001 - Langfuse down or misconfigured: run without traces
            self.client = None

    @property
    def enabled(self) -> bool:
        return self.client is not None

    @contextmanager
    def observe(self, name: str, as_type: str = "span", **kwargs: Any):
        if not self.client:
            yield _NullObservation()
            return
        with self.client.start_as_current_observation(name=name, as_type=as_type, **kwargs) as obs:
            yield obs

    def flush(self) -> None:
        if self.client:
            self.client.flush()
