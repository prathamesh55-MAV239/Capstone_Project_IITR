"""Paginated, rate-limited ticket ingestion against MockTicketAPI (Part A, Task 2)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import requests

from mock_api import MockTicketAPI

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_PATH = BASE_DIR / "outputs" / "ingest_report.json"


def _build_headers(send_auth: bool = True) -> dict[str, str]:
    if not send_auth:
        return {}
    token = os.environ.get("CARE_API_TOKEN", "demo-key")
    return {"Authorization": f"Bearer {token}"}


def _dedupe_tickets(rows: list[dict]) -> tuple[list[dict], int]:
    seen: set[str] = set()
    unique: list[dict] = []
    for row in rows:
        tid = row["ticket_id"]
        if tid in seen:
            continue
        seen.add(tid)
        unique.append(row)
    return unique, len(rows) - len(unique)


def fetch_all(
    api: MockTicketAPI,
    per_page: int = 50,
    sleep=time.sleep,
    headers: dict[str, str] | None = None,
) -> tuple[list[dict], dict]:
    """Fetch all ticket pages with retry, Retry-After handling, and first-seen deduplication."""
    req_headers = _build_headers(send_auth=True) if headers is None else headers
    rows: list[dict] = []
    stats = {
        "raw_rows_fetched": 0,
        "unique_tickets": 0,
        "duplicates_removed": 0,
        "api_calls": 0,
        "pages_with_data": 0,
        "rate_limited_429": 0,
        "timeouts": 0,
        "simulated_wait_seconds": 0,
    }

    page = 1
    while True:
        failures = 0
        backoff = 1
        while True:
            stats["api_calls"] += 1
            try:
                resp = api.get(page=page, per_page=per_page, headers=req_headers)
            except requests.exceptions.Timeout:
                failures += 1
                stats["timeouts"] += 1
                if failures >= 5:
                    raise RuntimeError(f"Page {page} failed after 5 consecutive timeouts")
                wait = backoff
                backoff *= 2
                sleep(wait)
                stats["simulated_wait_seconds"] += wait
                continue

            if resp.status_code in (400, 401):
                raise RuntimeError(f"Request failed with HTTP {resp.status_code}")

            if resp.status_code == 429:
                failures += 1
                stats["rate_limited_429"] += 1
                if failures >= 5:
                    raise RuntimeError(f"Page {page} failed after 5 consecutive HTTP 429 responses")
                retry_after = resp.headers.get("Retry-After")
                if retry_after is not None:
                    wait = int(retry_after)
                else:
                    wait = backoff
                    backoff *= 2
                sleep(wait)
                stats["simulated_wait_seconds"] += wait
                continue

            payload = resp.json()
            if not payload:
                unique, dupes = _dedupe_tickets(rows)
                stats["raw_rows_fetched"] = len(rows)
                stats["unique_tickets"] = len(unique)
                stats["duplicates_removed"] = dupes
                return unique, stats

            stats["pages_with_data"] += 1
            rows.extend(payload)
            page += 1
            break


def check_auth_failure() -> tuple[int, bool]:
    """Call a fresh MockTicketAPI without Authorization header and verify no retry occurs."""
    fresh_api = MockTicketAPI(str(BASE_DIR / "data" / "ticket_store.json"))
    status_code = 0
    try:
        fetch_all(fresh_api, per_page=50, sleep=lambda s: None, headers={})
    except RuntimeError as exc:
        if "401" in str(exc):
            status_code = 401
        elif "400" in str(exc):
            status_code = 400
    retried = fresh_api.calls > 1
    return status_code, retried


def main() -> None:
    api = MockTicketAPI(str(BASE_DIR / "data" / "ticket_store.json"))
    _, stats = fetch_all(api, per_page=50, sleep=lambda s: None)
    auth_status, auth_retried = check_auth_failure()
    report = {
        "raw_rows_fetched": stats["raw_rows_fetched"],
        "unique_tickets": stats["unique_tickets"],
        "duplicates_removed": stats["duplicates_removed"],
        "api_calls": stats["api_calls"],
        "pages_with_data": stats["pages_with_data"],
        "rate_limited_429": stats["rate_limited_429"],
        "timeouts": stats["timeouts"],
        "simulated_wait_seconds": stats["simulated_wait_seconds"],
        "auth_failure_status": auth_status,
        "auth_failure_retried": auth_retried,
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
