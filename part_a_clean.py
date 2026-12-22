"""Part A: Raw audit, schema validation, deterministic 10-step cleaning, and imputation experiment."""

from __future__ import annotations

import csv
import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path

import pandas as pd

from mock_api import MockTicketAPI
from part_a_ingest import fetch_all
from schema_check import MISSING_TOKENS, SCHEMA, safe_float, safe_int, validate_record

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CLEAN_DIR = DATA_DIR / "clean"
OUT_DIR = BASE_DIR / "outputs"

SUBSCRIBER_OUTPUT_COLS = [
    "subscriber_id",
    "name",
    "phone",
    "city",
    "plan_id",
    "contract",
    "tenure_months",
    "monthly_charges_inr",
    "support_calls_30d",
    "autopay",
    "signup_date",
    "cancellation_reason",
    "retention_offer_declined",
    "churned",
    "tenure_months_imputed",
    "monthly_charges_inr_imputed",
    "support_calls_30d_imputed",
    "billing_mismatch",
    "signup_date_invalid",
]

TICKET_COLS = [
    "ticket_id",
    "subscriber_id",
    "created_at",
    "category",
    "channel",
    "priority",
    "city",
    "agent_id",
    "resolution_hours",
    "text",
]


def _is_missing_raw(value: str) -> bool:
    return value.strip() in MISSING_TOKENS


def _collapse_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip())


def run_audit(raw_df: pd.DataFrame, valid_plans: set[str]) -> list[tuple[str, int]]:
    """Compute the 14 raw audit checks in exact required order."""
    df = raw_df.copy()
    exact_dupes = int(df.duplicated().sum())
    dedup_exact = df.drop_duplicates()
    key_dupes_after_exact = int(dedup_exact.duplicated(subset=["subscriber_id"]).sum())

    missing_tenure = int(df["tenure_months"].apply(_is_missing_raw).sum())
    missing_charges = int(df["monthly_charges_inr"].apply(_is_missing_raw).sum())
    missing_calls = int(df["support_calls_30d"].apply(_is_missing_raw).sum())
    missing_plan = int(df["plan_id"].apply(_is_missing_raw).sum())

    contract_distinct_raw = int(df["contract"].nunique())
    city_distinct_raw = int(df["city"].nunique())

    tenure_out_of_range = 0
    charges_not_positive = 0
    billing_mismatch = 0
    for row in df.to_dict(orient="records"):
        t_raw = row["tenure_months"]
        c_raw = row["monthly_charges_inr"]
        tb_raw = row["total_billed_inr"]
        t_val = None if _is_missing_raw(t_raw) else safe_int(t_raw)
        c_val = None if _is_missing_raw(c_raw) else safe_float(c_raw)
        t_in_range = t_val is not None and 1 <= t_val <= 72
        c_positive = c_val is not None and c_val > 0
        if t_val is not None and not t_in_range:
            tenure_out_of_range += 1
        if c_val is not None and not c_positive:
            charges_not_positive += 1
        if t_in_range and c_positive:
            tb_val = safe_float(tb_raw)
            if tb_val is None or abs(tb_val - (t_val * c_val)) > 1e-6:
                billing_mismatch += 1

    unparseable_signup = int(pd.to_datetime(df["signup_date"], errors="coerce").isna().sum())
    unknown_plan = int(
        sum(
            1
            for p in df["plan_id"]
            if not _is_missing_raw(p) and p.strip() not in valid_plans
        )
    )

    return [
        ("rows", len(df)),
        ("exact_duplicate_rows", exact_dupes),
        ("key_duplicate_rows_after_exact", key_dupes_after_exact),
        ("missing_tenure_months", missing_tenure),
        ("missing_monthly_charges_inr", missing_charges),
        ("missing_support_calls_30d", missing_calls),
        ("missing_plan_id", missing_plan),
        ("contract_distinct_raw", contract_distinct_raw),
        ("city_distinct_raw", city_distinct_raw),
        ("tenure_out_of_range", tenure_out_of_range),
        ("monthly_charges_not_positive", charges_not_positive),
        ("billing_total_mismatch", billing_mismatch),
        ("unparseable_signup_date", unparseable_signup),
        ("unknown_plan_id", unknown_plan),
    ]


def validate_table(df: pd.DataFrame, stage: str) -> list[tuple[str, str, str, int]]:
    """Run validate_record on every row and aggregate (stage, field, rule, violations)."""
    counts: Counter[tuple[str, str]] = Counter()
    rows_with_any = 0
    for record in df.to_dict(orient="records"):
        violations = validate_record(record, SCHEMA)
        if violations:
            rows_with_any += 1
            for pair in violations:
                counts[pair] += 1

    out = [(stage, field, rule, counts[(field, rule)]) for (field, rule) in sorted(counts.keys())]
    out.append((stage, "ALL", "rows_with_any_violation", rows_with_any))
    return out


def step1_trim_and_collapse(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        out[col] = out[col].astype(str).apply(_collapse_spaces)
    return out


def step2_replace_missing_tokens(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if col == "cancellation_reason":
            continue
        out[col] = out[col].apply(lambda v: "" if v in MISSING_TOKENS else v)
    return out


def step3_standardize_strings(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["name"] = out["name"].str.title()
    out["phone"] = out["phone"].apply(lambda v: re.sub(r"\D", "", v)[-10:])
    out["contract"] = (
        out["contract"]
        .str.lower()
        .str.replace(" ", "-", regex=False)
        .replace({"mnth-to-month": "month-to-month"})
    )
    out["city"] = out["city"].str.title()
    return out


def step4_deduplicate(df: pd.DataFrame) -> tuple[pd.DataFrame, int, int]:
    out = df.copy()
    before_exact = len(out)
    out = out.drop_duplicates(keep="first").copy()
    exact_dropped = before_exact - len(out)

    before_key = len(out)
    out["_row_order"] = range(len(out))
    out = out.sort_values(["subscriber_id", "last_updated", "_row_order"], ascending=[True, True, True])
    out = out.drop_duplicates(subset=["subscriber_id"], keep="last").copy()
    out = out.drop(columns=["_row_order"]).reset_index(drop=True)
    stale_dropped = before_key - len(out)
    return out, exact_dropped, stale_dropped


def step5_reject_bad_plans(df: pd.DataFrame, valid_plans: set[str]) -> tuple[pd.DataFrame, list[dict]]:
    out = df.copy()
    rejected: list[dict] = []
    keep_mask = []
    for row in out.to_dict(orient="records"):
        pid = row["plan_id"]
        if pid == "":
            rejected.append({"entity": "subscriber", "record_id": row["subscriber_id"], "reason": "missing_plan_id"})
            keep_mask.append(False)
        elif pid not in valid_plans:
            rejected.append({"entity": "subscriber", "record_id": row["subscriber_id"], "reason": "unknown_plan_id"})
            keep_mask.append(False)
        else:
            keep_mask.append(True)
    return out.loc[keep_mask].copy().reset_index(drop=True), rejected


def step6_convert_and_null_invalid(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["tenure_months"] = pd.to_numeric(out["tenure_months"], errors="coerce")
    out.loc[(out["tenure_months"] < 1) | (out["tenure_months"] > 72), "tenure_months"] = pd.NA

    out["monthly_charges_inr"] = pd.to_numeric(out["monthly_charges_inr"], errors="coerce")
    out.loc[out["monthly_charges_inr"] <= 0, "monthly_charges_inr"] = pd.NA

    out["support_calls_30d"] = pd.to_numeric(out["support_calls_30d"], errors="coerce")
    out["total_billed_inr"] = pd.to_numeric(out["total_billed_inr"], errors="coerce")
    out["retention_offer_declined"] = pd.to_numeric(out["retention_offer_declined"], errors="coerce").astype(int)
    out["churned"] = pd.to_numeric(out["churned"], errors="coerce").astype(int)
    return out


def step7_impute(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["tenure_months_imputed"] = out["tenure_months"].isna()
    out["monthly_charges_inr_imputed"] = out["monthly_charges_inr"].isna()
    out["support_calls_30d_imputed"] = out["support_calls_30d"].isna()

    tenure_median = out["tenure_months"].median()
    calls_median = out["support_calls_30d"].median()
    out["tenure_months"] = out["tenure_months"].fillna(tenure_median)
    out["support_calls_30d"] = out["support_calls_30d"].fillna(calls_median)

    plan_medians = out.groupby("plan_id")["monthly_charges_inr"].transform("median")
    out["monthly_charges_inr"] = out["monthly_charges_inr"].fillna(plan_medians)
    return out


def step8_parse_signup_date(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    parsed = pd.to_datetime(out["signup_date"], errors="coerce")
    out["signup_date_invalid"] = parsed.isna()
    out["signup_date"] = parsed.dt.strftime("%Y-%m-%d").fillna("")
    return out


def step9_flag_billing_mismatch(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    comparable = (~out["tenure_months_imputed"]) & (~out["monthly_charges_inr_imputed"])
    expected = out["tenure_months"] * out["monthly_charges_inr"]
    out["billing_mismatch"] = comparable & ((out["total_billed_inr"] - expected).abs() > 1e-6)
    return out


def step10_finalize_subscribers(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["tenure_months"] = out["tenure_months"].round().astype(int)
    out["support_calls_30d"] = out["support_calls_30d"].round().astype(int)
    out["retention_offer_declined"] = out["retention_offer_declined"].astype(int)
    out["churned"] = out["churned"].astype(int)
    out["monthly_charges_inr"] = out["monthly_charges_inr"].apply(
        lambda v: int(v) if float(v).is_integer() else round(float(v), 2)
    )
    out = out.sort_values("subscriber_id").reset_index(drop=True)
    return out[SUBSCRIBER_OUTPUT_COLS].copy()


def clean_subscribers_pipeline(raw_df: pd.DataFrame, valid_plans: set[str]) -> tuple[pd.DataFrame, list[dict], dict]:
    df = step1_trim_and_collapse(raw_df)
    df = step2_replace_missing_tokens(df)
    df = step3_standardize_strings(df)
    df, exact_dropped, stale_dropped = step4_deduplicate(df)
    df, rejected_subs = step5_reject_bad_plans(df, valid_plans)
    df = step6_convert_and_null_invalid(df)
    df = step7_impute(df)
    df = step8_parse_signup_date(df)
    df = step9_flag_billing_mismatch(df)
    clean_df = step10_finalize_subscribers(df)
    stats = {
        "exact_duplicates_dropped": int(exact_dropped),
        "stale_key_duplicates_dropped": int(stale_dropped),
        "rejected_subscribers": int(len(rejected_subs)),
        "imputed_tenure_months": int(clean_df["tenure_months_imputed"].sum()),
        "imputed_monthly_charges_inr": int(clean_df["monthly_charges_inr_imputed"].sum()),
        "imputed_support_calls_30d": int(clean_df["support_calls_30d_imputed"].sum()),
        "billing_mismatch_flagged": int(clean_df["billing_mismatch"].sum()),
        "signup_date_invalid_flagged": int(clean_df["signup_date_invalid"].sum()),
        "subscribers_out": int(len(clean_df)),
    }
    return clean_df, rejected_subs, stats


def clean_tickets(valid_sub_ids: set[str]) -> tuple[pd.DataFrame, list[dict]]:
    api = MockTicketAPI(str(DATA_DIR / "ticket_store.json"))
    tickets, _ = fetch_all(api, per_page=50, sleep=lambda s: None)
    kept: list[dict] = []
    rejected: list[dict] = []
    for t in tickets:
        if t["subscriber_id"] not in valid_sub_ids:
            rejected.append({"entity": "ticket", "record_id": t["ticket_id"], "reason": "orphan_subscriber"})
            continue
        row = {c: t[c] for c in TICKET_COLS}
        row["created_at"] = pd.to_datetime(row["created_at"]).strftime("%Y-%m-%dT%H:%M:%S")
        row["resolution_hours"] = "" if row["resolution_hours"] is None else row["resolution_hours"]
        kept.append(row)
    kept_df = pd.DataFrame(kept, columns=TICKET_COLS).sort_values("ticket_id").reset_index(drop=True)
    return kept_df, rejected


def clean_usage(usage_df: pd.DataFrame, valid_sub_ids: set[str]) -> tuple[pd.DataFrame, list[dict]]:
    df = usage_df.copy()
    mask = df["subscriber_id"].isin(valid_sub_ids)
    rejected = [
        {
            "entity": "monthly_usage",
            "record_id": f"{r['subscriber_id']}|{r['month']}",
            "reason": "orphan_subscriber",
        }
        for r in df.loc[~mask].to_dict(orient="records")
    ]
    kept_df = df.loc[mask].copy().reset_index(drop=True)
    return kept_df, rejected


def run_imputation_experiment(clean_subs: pd.DataFrame) -> list[tuple[str, float]]:
    base = clean_subs.loc[~clean_subs["monthly_charges_inr_imputed"]].sort_values("subscriber_id").reset_index(drop=True)
    rng = random.Random(7)
    holdout_idx = rng.sample(range(len(base)), 200)
    holdout_mask = base.index.isin(holdout_idx)
    train = base.loc[~holdout_mask]
    test = base.loc[holdout_mask].copy()
    truth = test["monthly_charges_inr"].astype(float)

    g_mean = float(train["monthly_charges_inr"].astype(float).mean())
    g_median = float(train["monthly_charges_inr"].astype(float).median())
    p_medians = train.groupby("plan_id")["monthly_charges_inr"].apply(lambda s: float(s.astype(float).median())).to_dict()

    mae_mean = float((truth - g_mean).abs().mean())
    mae_median = float((truth - g_median).abs().mean())
    mae_plan = float((truth - test["plan_id"].map(p_medians)).abs().mean())

    return [
        ("global_mean", round(mae_mean, 2)),
        ("global_median", round(mae_median, 2)),
        ("plan_median", round(mae_plan, 2)),
    ]


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    raw_subs = pd.read_csv(DATA_DIR / "raw_subscribers.csv", dtype=str, keep_default_na=False)
    plans_df = pd.read_csv(DATA_DIR / "plans.csv", dtype=str, keep_default_na=False)
    usage_df = pd.read_csv(DATA_DIR / "monthly_usage.csv", dtype=str, keep_default_na=False)
    valid_plans = set(plans_df["plan_id"].tolist())

    # Audit raw subscribers
    audit_rows = run_audit(raw_subs, valid_plans)
    with (OUT_DIR / "audit_report.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["check", "value"])
        w.writerows(audit_rows)

    # Run cleaning twice to prove determinism
    clean_subs_path = CLEAN_DIR / "subscribers.csv"
    clean_subs_1, rejected_subs, sub_stats = clean_subscribers_pipeline(raw_subs, valid_plans)
    clean_subs_1.to_csv(clean_subs_path, index=False)
    sha1 = _sha256_file(clean_subs_path)

    clean_subs_2, _, _ = clean_subscribers_pipeline(raw_subs, valid_plans)
    clean_subs_2.to_csv(clean_subs_path, index=False)
    sha2 = _sha256_file(clean_subs_path)

    # Clean tickets and monthly usage
    valid_sub_ids = set(clean_subs_2["subscriber_id"].tolist())
    tickets_df, rejected_tickets = clean_tickets(valid_sub_ids)
    tickets_df.to_csv(CLEAN_DIR / "tickets.csv", index=False)

    clean_usage_df, rejected_usage = clean_usage(usage_df, valid_sub_ids)
    clean_usage_df.to_csv(CLEAN_DIR / "monthly_usage.csv", index=False)

    # Write rejected rows
    rejected_all = rejected_subs + rejected_tickets + rejected_usage
    with (OUT_DIR / "rejected_rows.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["entity", "record_id", "reason"])
        w.writeheader()
        w.writerows(rejected_all)

    # Validate raw records and cleaned records (re-read as strings)
    clean_subs_str = pd.read_csv(clean_subs_path, dtype=str, keep_default_na=False)
    val_rows = validate_table(raw_subs, "raw") + validate_table(clean_subs_str, "clean")
    with (OUT_DIR / "validation_report.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["stage", "field", "rule", "violations"])
        w.writerows(val_rows)

    # Write clean log
    clean_log = {
        **sub_stats,
        "tickets_out": int(len(tickets_df)),
        "usage_rows_out": int(len(clean_usage_df)),
        "rejected_tickets": int(len(rejected_tickets)),
        "rejected_usage_rows": int(len(rejected_usage)),
        "sha256_run1": sha1,
        "sha256_run2": sha2,
    }
    (OUT_DIR / "clean_log.json").write_text(json.dumps(clean_log, indent=2) + "\n", encoding="utf-8")

    # Imputation experiment
    imp_rows = run_imputation_experiment(clean_subs_2)
    with (OUT_DIR / "imputation_experiment.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["strategy", "mae_inr"])
        w.writerows(imp_rows)

    print("clean_log:", json.dumps(clean_log))
    print("imputation_experiment:", imp_rows)


if __name__ == "__main__":
    main()
