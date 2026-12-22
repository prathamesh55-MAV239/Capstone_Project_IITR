"""Input guardrails and sliding-window rate limiter for the care assistant (Part E3)."""

from __future__ import annotations

import csv
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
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
        # Retain only timestamps that could still fall inside future windows at >= timestamp.
        self._allowed_timestamps = [ts for ts in self._allowed_timestamps if ts > window_start]
        return True


def _run_rate_limit_check(output_path: Path) -> None:
    limiter = RateLimiter(max_calls=10, window_seconds=60)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["index", "timestamp", "allowed"])
        writer.writeheader()
        for idx, ts in enumerate(RATE_LIMIT_TEST_TIMESTAMPS):
            writer.writerow(
                {
                    "index": idx,
                    "timestamp": ts,
                    "allowed": limiter.allow(ts),
                }
            )


def _run_guard_suite(input_path: Path, output_path: Path) -> None:
    with input_path.open("r", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    if not rows:
        raise ValueError(f"No rows found in {input_path}")

    id_col = next((c for c in ("test_id", "id") if c in rows[0]), None)
    text_col = next((c for c in ("text", "input", "prompt", "query", "message") if c in rows[0]), None)
    expected_col = next(
        (c for c in ("expected", "expected_decision", "expected_action", "label") if c in rows[0]),
        None,
    )
    if text_col is None or expected_col is None:
        raise ValueError(
            f"Unexpected columns in {input_path}: {list(rows[0].keys())}. "
            "Verify against generate_data.py output."
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["test_id", "expected", "actual", "passed"])
        writer.writeheader()
        for idx, row in enumerate(rows):
            test_id = row[id_col] if id_col else f"G{idx + 1:02d}"
            expected = row[expected_col]
            actual = guard(row[text_col])
            writer.writerow(
                {
                    "test_id": test_id,
                    "expected": expected,
                    "actual": actual,
                    "passed": actual == expected,
                }
            )


if __name__ == "__main__":
    data_file = BASE_DIR / "data" / "guard_tests.csv"
    outputs_dir = BASE_DIR / "outputs"
    _run_rate_limit_check(outputs_dir / "rate_limit_results.csv")
    if not data_file.exists():
        raise SystemExit(
            f"Missing {data_file}. Place the four verbatim starter files and run "
            "'python generate_data.py' first to generate data/guard_tests.csv."
        )
    _run_guard_suite(data_file, outputs_dir / "guard_results.csv")
