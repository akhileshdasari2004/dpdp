"""Per-client token bucket, in memory. Keys are identified by a SHA-256 digest, never stored or logged raw.

The bucket holds `per_minute` tokens and refills at `per_minute / 60` tokens per second. A request that finds
no token is refused with 429 before it reaches detection or a provider. The table is bounded: the least recently
used identity is dropped when it is full, so a flood of distinct keys cannot grow memory without limit.
"""

from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict


class TokenBucketLimiter:
    def __init__(self, per_minute: int, max_identities: int = 1024, clock=time.monotonic) -> None:
        if per_minute < 1:
            raise ValueError("per_minute must be at least 1 (rate limiting is never disabled)")
        self.capacity = float(per_minute)
        self.refill_per_s = per_minute / 60.0
        self.max_identities = max_identities
        self._clock = clock
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()  # digest -> (tokens, last)
        self._lock = threading.Lock()

    @staticmethod
    def identity(secret: str) -> str:
        return hashlib.sha256(secret.encode("utf-8")).hexdigest()

    def allow(self, secret: str) -> tuple[bool, float]:
        """Returns (allowed, retry_after_seconds)."""
        key = self.identity(secret)
        now = self._clock()
        with self._lock:
            tokens, last = self._buckets.get(key, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) * self.refill_per_s)
            if tokens >= 1.0:
                tokens -= 1.0
                allowed, retry = True, 0.0
            else:
                allowed, retry = False, (1.0 - tokens) / self.refill_per_s
            self._buckets[key] = (tokens, now)
            self._buckets.move_to_end(key)
            while len(self._buckets) > self.max_identities:
                self._buckets.popitem(last=False)
        return allowed, retry

    def __len__(self) -> int:
        return len(self._buckets)
