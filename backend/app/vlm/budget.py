from __future__ import annotations

import hashlib
import io
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, date, datetime


def compute_dhash64(image_bytes: bytes) -> int | None:
    """Compute a 64-bit perceptual difference hash (dHash) for near-duplicate frame detection.

    Returns None if the image cannot be decoded (e.g., synthetic header-only test bytes).
    """
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            gray = img.convert("L").resize((9, 8), Image.Resampling.BILINEAR)
            pixels = (
                list(gray.get_flattened_data())
                if hasattr(gray, "get_flattened_data")
                else list(gray.getdata())
            )
    except Exception:
        return None

    bits = 0
    for row in range(8):
        row_offset = row * 9
        for col in range(8):
            left = pixels[row_offset + col]
            right = pixels[row_offset + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return bits


def hamming_distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


@dataclass
class CachedVlmEntry:
    value: dict
    expires_at: float
    avoided_cost_usd: float
    zone_name: str
    model_name: str
    dhash: int | None = None


class VlmResponseCache:
    """Two-tier bounded TTL cache: exact SHA-256 + 64-bit perceptual dHash (near-duplicates)."""

    def __init__(
        self,
        max_entries: int = 64,
        ttl_seconds: int = 120,
        perceptual_max_distance: int = 4,
    ) -> None:
        self.max_entries = max_entries
        self.ttl_seconds = ttl_seconds
        self.perceptual_max_distance = perceptual_max_distance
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

    def lookup(
        self,
        *,
        exact_key: str,
        dhash: int | None,
        zone_name: str,
        model_name: str,
    ) -> tuple[dict | None, str | None]:
        """Return (cached_dict, hit_kind) where hit_kind is 'exact', 'perceptual', or None."""
        now = time.monotonic()
        # 1. Fast exact SHA-256 lookup
        exact = self._store.get(exact_key)
        if exact is not None:
            if now < exact.expires_at:
                self._store.move_to_end(exact_key)
                return exact.value, "exact"
            self._store.pop(exact_key, None)

        # 2. Perceptual dHash scan for near-identical webcam frames (sensor flicker / noise)
        if dhash is not None:
            expired: list[str] = []
            for key, entry in reversed(list(self._store.items())):
                if now >= entry.expires_at:
                    expired.append(key)
                    continue
                if entry.zone_name != zone_name or entry.model_name != model_name:
                    continue
                if (
                    entry.dhash is not None
                    and hamming_distance(dhash, entry.dhash) <= self.perceptual_max_distance
                ):
                    self._store.move_to_end(key)
                    return entry.value, "perceptual"
            for key in expired:
                self._store.pop(key, None)

        return None, None

    def get(self, key: str) -> dict | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.monotonic() >= entry.expires_at:
            self._store.pop(key, None)
            return None
        self._store.move_to_end(key)
        return entry.value

    def set(
        self,
        key: str,
        value: dict,
        avoided_cost_usd: float,
        *,
        zone_name: str = "",
        model_name: str = "",
        dhash: int | None = None,
    ) -> None:
        self._store[key] = CachedVlmEntry(
            value=value,
            expires_at=time.monotonic() + self.ttl_seconds,
            avoided_cost_usd=avoided_cost_usd,
            zone_name=zone_name,
            model_name=model_name,
            dhash=dhash,
        )
        self._store.move_to_end(key)
        while len(self._store) > self.max_entries:
            self._store.popitem(last=False)


class DailyBudgetGuard:
    """Hard daily spend circuit-breaker + FinOps cache/routing telemetry."""

    def __init__(self, daily_budget_usd: float = 0.10) -> None:
        self.daily_budget_usd = max(0.0, daily_budget_usd)
        self._day: date = datetime.now(UTC).date()
        self.calls: int = 0
        self.cache_hits: int = 0
        self.exact_cache_hits: int = 0
        self.perceptual_cache_hits: int = 0
        self.escalations_to_flash: int = 0
        self.tokens_in: int = 0
        self.tokens_out: int = 0
        self.total_cost_usd: float = 0.0
        self.saved_cost_usd: float = 0.0

    def _roll_day_if_needed(self) -> None:
        today = datetime.now(UTC).date()
        if today != self._day:
            self._day = today
            self.calls = 0
            self.cache_hits = 0
            self.exact_cache_hits = 0
            self.perceptual_cache_hits = 0
            self.escalations_to_flash = 0
            self.tokens_in = 0
            self.tokens_out = 0
            self.total_cost_usd = 0.0
            self.saved_cost_usd = 0.0

    def has_budget(self) -> bool:
        self._roll_day_if_needed()
        # 0.0 acts as a strict emergency kill-switch (blocks all paid VLM calls).
        return self.total_cost_usd < self.daily_budget_usd

    def record_call(
        self,
        *,
        input_tokens: int,
        output_tokens: int,
        cost_usd: float,
        escalated: bool = False,
    ) -> None:
        self._roll_day_if_needed()
        self.calls += 1
        self.tokens_in += input_tokens
        self.tokens_out += output_tokens
        self.total_cost_usd = round(self.total_cost_usd + cost_usd, 6)
        if escalated:
            self.escalations_to_flash += 1

    def record_cache_hit(self, *, avoided_cost_usd: float, kind: str = "exact") -> None:
        self._roll_day_if_needed()
        self.cache_hits += 1
        if kind == "perceptual":
            self.perceptual_cache_hits += 1
        else:
            self.exact_cache_hits += 1
        self.saved_cost_usd = round(self.saved_cost_usd + avoided_cost_usd, 6)

    def stats(self) -> dict:
        self._roll_day_if_needed()
        remaining = max(0.0, round(self.daily_budget_usd - self.total_cost_usd, 6))
        return {
            "day": self._day.isoformat(),
            "calls": self.calls,
            "cache_hits": self.cache_hits,
            "exact_cache_hits": self.exact_cache_hits,
            "perceptual_cache_hits": self.perceptual_cache_hits,
            "escalations_to_flash": self.escalations_to_flash,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "total_cost_usd": self.total_cost_usd,
            "saved_cost_usd": self.saved_cost_usd,
            "daily_budget_usd": self.daily_budget_usd,
            "remaining_budget_usd": remaining,
        }
