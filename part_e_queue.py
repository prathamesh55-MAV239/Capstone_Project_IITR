"""Part E5: Risk-aware vs urgency-only support ticket priority queues."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
CLEAN_DIR = BASE_DIR / "data" / "clean"
OUT_DIR = BASE_DIR / "outputs"

URGENCY_RANK = {"urgent": 0, "normal": 1, "low": 2}
BAND_RANK = {"High": 0, "Medium": 1, "Low": 2}
QUEUE_SIZE = 25


def _distinct_churn_rate(queue_df: pd.DataFrame) -> tuple[int, float]:
    distinct = queue_df.drop_duplicates(subset=["subscriber_id"])
    return int(len(distinct)), round(float(distinct["churned"].mean()), 4)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ext = pd.read_csv(OUT_DIR / "extraction_results.csv")
    accepted = ext.loc[ext["status"] == "accepted"].copy()

    tickets = pd.read_csv(CLEAN_DIR / "tickets.csv")[["ticket_id", "subscriber_id", "created_at"]]
    scores = pd.read_csv(OUT_DIR / "churn_scores.csv")
    features = pd.read_csv(OUT_DIR / "subscriber_features.csv")[["subscriber_id", "churned"]]

    base_churn_rate = round(float(features["churned"].mean()), 4)

    merged = (
        accepted.merge(tickets, on="ticket_id", how="inner")
        .merge(scores, on="subscriber_id", how="inner")
        .merge(features, on="subscriber_id", how="inner")
    )
    merged["_urg_rank"] = merged["urgency"].map(URGENCY_RANK)
    merged["_band_rank"] = merged["risk_band"].map(BAND_RANK)

    urgency_only = (
        merged.sort_values(["_urg_rank", "created_at", "ticket_id"], ascending=[True, True, True])
        .head(QUEUE_SIZE)
        .reset_index(drop=True)
    )
    risk_aware = (
        merged.sort_values(["_urg_rank", "_band_rank", "created_at", "ticket_id"], ascending=[True, True, True, True])
        .head(QUEUE_SIZE)
        .reset_index(drop=True)
    )

    out_cols = ["ticket_id", "subscriber_id", "urgency", "issue_type", "risk_band", "churn_probability"]
    risk_aware[out_cols].to_csv(OUT_DIR / "priority_queue.csv", index=False)

    uo_n, uo_rate = _distinct_churn_rate(urgency_only)
    ra_n, ra_rate = _distinct_churn_rate(risk_aware)
    low_band_in_uo = int((urgency_only["risk_band"] == "Low").sum())

    evaluation = {
        "base_churn_rate": base_churn_rate,
        "urgency_only_distinct_subscribers": uo_n,
        "urgency_only_churn_rate": uo_rate,
        "risk_aware_distinct_subscribers": ra_n,
        "risk_aware_churn_rate": ra_rate,
        "risk_aware_lift": round(ra_rate / base_churn_rate, 2),
        "urgency_only_low_band_tickets": low_band_in_uo,
    }
    (OUT_DIR / "queue_evaluation.json").write_text(json.dumps(evaluation, indent=2) + "\n", encoding="utf-8")

    print("queue_evaluation:", json.dumps(evaluation))
    print("priority_queue first row:", risk_aware[out_cols].iloc[0].to_dict())


if __name__ == "__main__":
    main()
