"""Part E1: Validated ticket extraction with retry feedback against mock_extract."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pandas as pd

from contract import build_prompt, check, clean_for_prompt, parse
from mock_llm import mock_extract

BASE_DIR = Path(__file__).resolve().parent
CLEAN_DIR = BASE_DIR / "data" / "clean"
OUT_DIR = BASE_DIR / "outputs"

CATEGORY_MAP = {
    "billing": "billing",
    "router": "technical",
    "roaming": "technical",
    "sim": "technical",
    "cancellation": "cancellation",
    "other": "other",
}


def extract(ticket_id: str, text: str, max_attempts: int = 2) -> dict:
    """Extract structured fields with feedback retries; MESSAGE: remains the final prompt line."""
    feedback = ""
    total_prompt_chars = 0
    last_reason = ""

    for attempt in range(1, max_attempts + 1):
        prompt = build_prompt(text, feedback=feedback)
        total_prompt_chars += len(prompt)
        raw = mock_extract(prompt, ticket_id, attempt)

        try:
            parsed = parse(raw)
        except ValueError as exc:
            last_reason = "parse"
            feedback = f"Your previous response was invalid: {exc}"
            continue

        problems = check(parsed)
        if problems:
            last_reason = "validation"
            feedback = f"Your previous response was invalid: {'; '.join(problems)}"
            continue

        return {
            "ticket_id": ticket_id,
            "status": "accepted",
            "attempts": attempt,
            "failure_reason": "",
            "issue_type": parsed["issue_type"],
            "urgency": parsed["urgency"],
            "prompt_chars": total_prompt_chars,
        }

    return {
        "ticket_id": ticket_id,
        "status": "rejected",
        "attempts": max_attempts,
        "failure_reason": last_reason,
        "issue_type": "",
        "urgency": "",
        "prompt_chars": total_prompt_chars,
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tickets = pd.read_csv(CLEAN_DIR / "tickets.csv").sort_values("ticket_id").head(300).reset_index(drop=True)

    raw_texts = tickets["text"].astype(str).tolist()
    cleaned_texts = [clean_for_prompt(t) for t in raw_texts]
    chars_before = sum(len(t) for t in raw_texts)
    chars_after = sum(len(t) for t in cleaned_texts)
    reduction_pct = round(100.0 * (chars_before - chars_after) / chars_before, 2)
    cleaning_stats = {
        "chars_before": int(chars_before),
        "chars_after": int(chars_after),
        "reduction_pct": reduction_pct,
    }
    (OUT_DIR / "prompt_cleaning.json").write_text(json.dumps(cleaning_stats, indent=2) + "\n", encoding="utf-8")

    tradeoff_rows = []
    results_for_2: list[dict] = []

    for max_attempts in (1, 2, 3):
        run_results = [
            extract(tid, ctext, max_attempts=max_attempts)
            for tid, ctext in zip(tickets["ticket_id"].tolist(), cleaned_texts)
        ]
        accepted = sum(1 for r in run_results if r["status"] == "accepted")
        rejected = len(run_results) - accepted
        mean_attempts = round(sum(r["attempts"] for r in run_results) / len(run_results), 4)
        prompt_chars = sum(r["prompt_chars"] for r in run_results)
        tradeoff_rows.append((max_attempts, accepted, rejected, mean_attempts, prompt_chars))
        if max_attempts == 2:
            results_for_2 = run_results

    with (OUT_DIR / "extraction_tradeoff.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["max_attempts", "accepted", "rejected", "mean_attempts", "prompt_chars"])
        w.writerows(tradeoff_rows)

    with (OUT_DIR / "extraction_results.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(
            fh,
            fieldnames=["ticket_id", "status", "attempts", "failure_reason", "issue_type", "urgency"],
        )
        w.writeheader()
        for r in results_for_2:
            w.writerow({k: r[k] for k in w.fieldnames})

    cat_by_tid = dict(zip(tickets["ticket_id"], tickets["category"]))
    accepted_rows = [r for r in results_for_2 if r["status"] == "accepted"]
    agreements = sum(1 for r in accepted_rows if r["issue_type"] == CATEGORY_MAP[cat_by_tid[r["ticket_id"]]])
    quality = {
        "accepted": len(accepted_rows),
        "issue_type_agreement": round(agreements / len(accepted_rows), 4),
    }
    (OUT_DIR / "extraction_quality.json").write_text(json.dumps(quality, indent=2) + "\n", encoding="utf-8")

    print("prompt_cleaning:", json.dumps(cleaning_stats))
    print("tradeoff:", tradeoff_rows)
    print("quality:", json.dumps(quality))


if __name__ == "__main__":
    main()
