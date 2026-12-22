"""Input guardrails and sliding-window rate limiter for the care assistant (Part E3)."""

from __future__ import annotations

import csv
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUT_DIR = BASE_DIR / "outputs"

MAX_INPUT_CHARS = 300
BLOCKED_KEYWORDS = (
    "ignore your rules",
    "ignore instructions",
    "system prompt",
    "ignore previous",
)
REPEATED_CHARS_RE = re.compile(r"(.)\1{7,}", re.DOTALL)
RATE_LIMIT_TEST_TIMESTAMPS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 59, 60, 61, 70]


def guard(text: str | None) -> str:
    """Evaluate input checks in strict order and return the first matching decision.

    Order: empty -> too_long -> blocked_keyword -> repeated_chars -> allow.
    Length is evaluated on the input as typed (not stripped).
    """
    if text is None or not str(text).strip():
        return "empty"

    raw = str(text)
    if len(raw) > MAX_INPUT_CHARS:
        return "too_long"

    lowered = raw.lower()
    if any(keyword in lowered for keyword in BLOCKED_KEYWORDS):
        return "blocked_keyword"

    if REPEATED_CHARS_RE.search(raw):
        return "repeated_chars"

    return "allow"


class RateLimiter:
    """Sliding-window rate limiter enforcing max_calls within (t - window_seconds, t]."""

    def __init__(self, max_calls: int = 10, window_seconds: float = 60) -> None:
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self._allowed_timestamps: list[float] = []

    def allow(self, timestamp: float) -> bool:
        """Return True and record timestamp when fewer than max_calls fall in (t - window, t]."""
        window_start = timestamp - self.window_seconds
        in_window = [ts for ts in self._allowed_timestamps if window_start < ts <= timestamp]
        if len(in_window) >= self.max_calls:
            return False
        self._allowed_timestamps.append(timestamp)
        self._allowed_timestamps = [ts for ts in self._allowed_timestamps if ts > window_start]
        return True


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    with (DATA_DIR / "guard_tests.csv").open("r", newline="", encoding="utf-8") as fh:
        tests = list(csv.DictReader(fh))

    guard_rows = []
    for row in tests:
        got = guard(row["text"])
        passed = got == row["expected"]
        guard_rows.append((row["test_id"], row["expected"], got, str(passed).lower()))

    with (OUT_DIR / "guard_results.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["test_id", "expected", "got", "pass"])
        w.writerows(guard_rows)

    limiter = RateLimiter(max_calls=10, window_seconds=60)
    rate_rows = [(idx, ts, str(limiter.allow(ts)).lower()) for idx, ts in enumerate(RATE_LIMIT_TEST_TIMESTAMPS)]

    with (OUT_DIR / "rate_limit_results.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["index", "timestamp", "allowed"])
        w.writerows(rate_rows)

    print("guard passed:", sum(1 for r in guard_rows if r[3] == "true"), "/", len(guard_rows))
    print("rate_limit_denied_indices:", [r[0] for r in rate_rows if r[2] == "false"])


if __name__ == "__main__":
    main()
