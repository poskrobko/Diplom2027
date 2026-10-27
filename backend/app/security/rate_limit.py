"""Ограничение неудачных попыток входа: не более 5 за 5 минут на пару (IP, email). Хранение в памяти."""

import time
from collections import defaultdict, deque


class LoginRateLimiter:
    def __init__(self, max_failures: int = 5, window_s: float = 300.0):
        self.max_failures = max_failures
        self.window_s = window_s
        self._failures: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def _prune(self, key: tuple[str, str], now: float) -> deque[float]:
        bucket = self._failures[key]
        while bucket and now - bucket[0] > self.window_s:
            bucket.popleft()
        return bucket

    def is_blocked(self, ip: str, email: str) -> bool:
        key = (ip, email)
        return len(self._prune(key, time.monotonic())) >= self.max_failures

    def register_failure(self, ip: str, email: str) -> None:
        key = (ip, email)
        now = time.monotonic()
        self._prune(key, now).append(now)

    def reset(self, ip: str, email: str) -> None:
        self._failures.pop((ip, email), None)

    def clear(self) -> None:
        self._failures.clear()


login_limiter = LoginRateLimiter()
