from __future__ import annotations

import hashlib
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date


@dataclass
class CachedVlmEntry:
    value: dict
    expires_at: float
    avoided_cost_usd: float


class VlmResponseCache:
    """Bounded TTL cache preventing repeat VLM charges for identical snapshots."""

    def __init__(self, max_entries: int = 64, ttl_seconds: int = 120) -> None:
        self.max_entries = max_entries
        self.ttl_seconds = ttl_seconds
        self._store: OrderedDict[str, CachedVlmEntry] = OrderedDict()

    @staticmethod
    def fingerprint(image_bytes: bytes, zone_name: str, model_name: str) -> str:
        h = hashlib.sha256()
        h.update(model_name.encode("utf-8"))
        h.update(b"|")
        h.update(zone_name.encode("utf-8"))
        h.update(b"|")
        h.update(image_bytes)
        return h.hexdigest()

    def get(self, key: str) -> dict | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.monotonic() >= entry.expires_at:
            self._store.pop(key, None)
            return None
        self._store.move_to_end(key)
        return entry.value

    def set(self, key: str, value: dict, avoided_cost_usd: float) -> None:
        self._store[key] = CachedVlmEntry(
            value=value,
            expires_at=time.monotonic() + self.ttl_seconds,
            avoided_cost_usd=avoided_cost_usd,
        )
        self._store.move_to_end(key)
        while len(self._store) > self.max_entries:
            self._store.popitem(last=False)


class DailyBudgetGuard:
    """Hard daily spend circuit-breaker to prevent accidental runaway VLM bills."""

    def __init__(self, daily_budget_usd: float = 0.25) -> None:
        self.daily_budget_usd = max(0.0, daily_budget_usd)
        self._day: date = date.today()
        self.calls: int = 0
        self.cache_hits: int = 0
        self.tokens_in: int = 0
        self.tokens_out: int = 0
        self.total_cost_usd: float = 0.0
        self.saved_cost_usd: float = 0.0

    def _roll_day_if_needed(self) -> None:
        today = date.today()
        if today != self._day:
            self._day = today
            self.calls = 0
            self.cache_hits = 0
            self.tokens_in = 0
            self.tokens_out = 0
            self.total_cost_usd = 0.0
            self.saved_cost_usd = 0.0

    def has_budget(self) -> bool:
        self._roll_day_if_needed()
        if self.daily_budget_usd == 0.0:
            return True
        return self.total_cost_usd < self.daily_budget_usd

    def record_call(self, *, input_tokens: int, output_tokens: int, cost_usd: float) -> None:
        self._roll_day_if_needed()
        self.calls += 1
        self.tokens_in += input_tokens
        self.tokens_out += output_tokens
        self.total_cost_usd = round(self.total_cost_usd + cost_usd, 6)

    def record_cache_hit(self, *, avoided_cost_usd: float) -> None:
        self._roll_day_if_needed()
        self.cache_hits += 1
        self.saved_cost_usd = round(self.saved_cost_usd + avoided_cost_usd, 6)

    def stats(self) -> dict:
        self._roll_day_if_needed()
        remaining = max(0.0, round(self.daily_budget_usd - self.total_cost_usd, 6))
        return {
            "day": self._day.isoformat(),
            "calls": self.calls,
            "cache_hits": self.cache_hits,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "total_cost_usd": self.total_cost_usd,
            "saved_cost_usd": self.saved_cost_usd,
            "daily_budget_usd": self.daily_budget_usd,
            "remaining_budget_usd": remaining,
        }
