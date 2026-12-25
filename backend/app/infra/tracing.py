from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from uuid import uuid4


def parse_traceparent(header_value: str | None) -> str:
    """Extract W3C traceparent trace-id when valid, else mint a fresh 32-hex trace id."""
    if header_value:
        parts = header_value.strip().split("-")
        if len(parts) == 4 and len(parts[1]) == 32:
            return parts[1]
    return uuid4().hex


@dataclass
class SpanRecord:
    name: str
    duration_ms: float


@dataclass
class RequestTracer:
    """Lightweight OpenTelemetry-compatible span collector (zero heavy SDK bloat)."""

    trace_id: str = field(default_factory=lambda: uuid4().hex)
    spans: list[SpanRecord] = field(default_factory=list)

    @contextmanager
    def span(self, name: str) -> Iterator[None]:
        t0 = time.perf_counter()
        try:
            yield
        finally:
            dur = round((time.perf_counter() - t0) * 1000.0, 2)
            self.spans.append(SpanRecord(name=name, duration_ms=dur))

    def to_server_timing_header(self) -> str:
        return ", ".join(f"{s.name};dur={s.duration_ms}" for s in self.spans)

    def to_dict(self) -> dict[str, float]:
        return {s.name: s.duration_ms for s in self.spans}
