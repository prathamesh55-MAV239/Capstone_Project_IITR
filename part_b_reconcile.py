# SQLite rounds half values away from zero while pandas rounds half values to the even digit.
# Because the two engines can differ by 0.01 on an exact half (e.g. S1861: -15.63 vs -15.62),
# numeric comparisons use tolerance abs(a - b) <= 0.01 + 1e-9 (or np.isclose with atol=0.01 + 1e-9, rtol=0).
"""Reconcile SQLite query outputs against pandas and DuckDB, and record engine timings (Part B)."""

from __future__ import annotations

import csv
import shutil
import sqlite3
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUT_DIR = BASE_DIR / "outputs"
DB_PATH = DATA_DIR / "care.db"
TOL = 0.01 + 1e-9


def _dfs_match(sql_df: pd.DataFrame, other_df: pd.DataFrame) -> bool:
    if list(sql_df.columns) != list(other_df.columns):
        return False
    if len(sql_df) != len(other_df):
        return False
    for col in sql_df.columns:
        a = sql_df[col]
        b = other_df[col]
        if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
            a_num = a.astype(float).to_numpy()
            b_num = b.astype(float).to_numpy()
            if not np.all(np.isclose(a_num, b_num, atol=TOL, rtol=0, equal_nan=True)):
                return False
        else:
            if not (a.fillna("").astype(str).to_numpy() == b.fillna("").astype(str).to_numpy()).all():
                return False
    return True


def pandas_q02(plans: pd.DataFrame, subs: pd.DataFrame) -> pd.DataFrame:
    merged = subs.merge(plans[["plan_id"]], on="plan_id", how="inner")
    out = (
        merged.groupby("plan_id", as_index=False)
        .agg(
            subscribers=("subscriber_id", "count"),
            avg_charges_inr=("monthly_charges_inr", lambda s: round(float(s.mean()), 2)),
            churn_rate_pct=("churned", lambda s: round(100.0 * float(s.sum()) / len(s), 2)),
        )
        .sort_values("plan_id")
        .reset_index(drop=True)
    )
    return out


def pandas_q03(plans: pd.DataFrame, subs: pd.DataFrame) -> pd.DataFrame:
    counts = subs.groupby("plan_id")["subscriber_id"].count().rename("subscribers")
    out = plans[["plan_id", "plan_name"]].merge(counts, on="plan_id", how="left")
    out["subscribers"] = out["subscribers"].fillna(0).astype(int)
    return out.sort_values("plan_id").reset_index(drop=True)


def pandas_q05(tickets: pd.DataFrame) -> pd.DataFrame:
    billing = set(tickets.loc[tickets["category"] == "billing", "subscriber_id"])
    router = set(tickets.loc[tickets["category"] == "router", "subscriber_id"])
    return pd.DataFrame(
        [
            {
                "n_union_all": len(billing) + len(router),
                "n_union": len(billing | router),
                "n_intersect": len(billing & router),
                "n_billing_only": len(billing - router),
            }
        ]
    )


def pandas_q07(subs: pd.DataFrame) -> pd.DataFrame:
    df = subs[["city", "subscriber_id", "monthly_charges_inr"]].copy()
    df = df.sort_values(["city", "monthly_charges_inr", "subscriber_id"], ascending=[True, False, True])
    df["row_num"] = df.groupby("city").cumcount() + 1
    df["rnk"] = df.groupby("city")["monthly_charges_inr"].rank(method="min", ascending=False).astype(int)
    df["dense_rnk"] = df.groupby("city")["monthly_charges_inr"].rank(method="dense", ascending=False).astype(int)
    df["city_avg_charges_inr"] = df.groupby("city")["monthly_charges_inr"].transform("mean").round(2)
    out = df.loc[df["row_num"] <= 3].sort_values(["city", "row_num"]).reset_index(drop=True)
    return out[
        ["city", "subscriber_id", "monthly_charges_inr", "row_num", "rnk", "dense_rnk", "city_avg_charges_inr"]
    ]


def pandas_q08(usage: pd.DataFrame) -> pd.DataFrame:
    df = usage.sort_values(["subscriber_id", "month"]).copy()
    df["usage_sep_gb"] = df.groupby("subscriber_id")["data_gb"].shift(1)
    df["usage_3m_avg_gb"] = (
        df.groupby("subscriber_id")["data_gb"]
        .rolling(3, min_periods=1)
        .mean()
        .reset_index(level=0, drop=True)
        .round(2)
    )
    oct_df = df.loc[df["month"] == "2026-10"].copy()
    oct_df["usage_oct_gb"] = oct_df["data_gb"]
    oct_df["usage_change_pct"] = (
        100.0 * (oct_df["usage_oct_gb"] - oct_df["usage_sep_gb"]) / oct_df["usage_sep_gb"]
    ).round(2)
    return (
        oct_df[["subscriber_id", "usage_oct_gb", "usage_sep_gb", "usage_change_pct", "usage_3m_avg_gb"]]
        .sort_values("subscriber_id")
        .reset_index(drop=True)
    )


def duckdb_q07(subs: pd.DataFrame) -> pd.DataFrame:
    _ = subs
    return duckdb.sql(
        """
        WITH ranked AS (
            SELECT
                city,
                subscriber_id,
                monthly_charges_inr,
                ROW_NUMBER() OVER (PARTITION BY city ORDER BY monthly_charges_inr DESC, subscriber_id ASC) AS row_num,
                RANK() OVER (PARTITION BY city ORDER BY monthly_charges_inr DESC) AS rnk,
                DENSE_RANK() OVER (PARTITION BY city ORDER BY monthly_charges_inr DESC) AS dense_rnk,
                ROUND(AVG(monthly_charges_inr) OVER (PARTITION BY city), 2) AS city_avg_charges_inr
            FROM subs
        )
        SELECT city, subscriber_id, monthly_charges_inr, row_num, rnk, dense_rnk, city_avg_charges_inr
        FROM ranked
        WHERE row_num <= 3
        ORDER BY city ASC, row_num ASC
        """
    ).df()


def duckdb_q08(usage: pd.DataFrame) -> pd.DataFrame:
    _ = usage
    return duckdb.sql(
        """
        WITH lagged AS (
            SELECT
                subscriber_id,
                month,
                data_gb AS usage_oct_gb,
                LAG(data_gb) OVER (PARTITION BY subscriber_id ORDER BY month) AS usage_sep_gb,
                ROUND(
                    AVG(data_gb) OVER (
                        PARTITION BY subscriber_id
                        ORDER BY month
                        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
                    ),
                    2
                ) AS usage_3m_avg_gb
            FROM usage
        )
        SELECT
            subscriber_id,
            usage_oct_gb,
            usage_sep_gb,
            ROUND(100.0 * (usage_oct_gb - usage_sep_gb) / usage_sep_gb, 2) AS usage_change_pct,
            usage_3m_avg_gb
        FROM lagged
        WHERE month = '2026-10'
        ORDER BY subscriber_id ASC
        """
    ).df()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Copy q09_features to outputs/subscriber_features.csv
    shutil.copyfile(OUT_DIR / "sql_q09_features.csv", OUT_DIR / "subscriber_features.csv")

    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")
    try:
        plans = pd.read_sql_query("SELECT * FROM plans", con)
        subs = pd.read_sql_query("SELECT * FROM subscribers", con)
        tickets = pd.read_sql_query("SELECT * FROM tickets", con)
        usage = pd.read_sql_query("SELECT * FROM monthly_usage", con)

        # Unpaged q01 count
        unpaged_sql = """
            SELECT subscriber_id
            FROM subscribers
            WHERE city IN ('Delhi', 'Pune')
              AND monthly_charges_inr BETWEEN 600 AND 900
              AND name LIKE 'A%'
        """
        unpaged_count = len(pd.read_sql_query(unpaged_sql, con))
        (OUT_DIR / "q01_unpaged_rows.txt").write_text(f"{unpaged_count}\n", encoding="utf-8")

        # SQLite queries for timings
        q07_sql_text = """
            WITH ranked AS (
                SELECT city, subscriber_id, monthly_charges_inr,
                    ROW_NUMBER() OVER (PARTITION BY city ORDER BY monthly_charges_inr DESC, subscriber_id ASC) AS row_num,
                    RANK() OVER (PARTITION BY city ORDER BY monthly_charges_inr DESC) AS rnk,
                    DENSE_RANK() OVER (PARTITION BY city ORDER BY monthly_charges_inr DESC) AS dense_rnk,
                    ROUND(AVG(monthly_charges_inr) OVER (PARTITION BY city), 2) AS city_avg_charges_inr
                FROM subscribers
            )
            SELECT city, subscriber_id, monthly_charges_inr, row_num, rnk, dense_rnk, city_avg_charges_inr
            FROM ranked WHERE row_num <= 3 ORDER BY city ASC, row_num ASC
        """
        q08_sql_text = """
            WITH lagged AS (
                SELECT subscriber_id, month, data_gb AS usage_oct_gb,
                    LAG(data_gb) OVER (PARTITION BY subscriber_id ORDER BY month) AS usage_sep_gb,
                    ROUND(AVG(data_gb) OVER (PARTITION BY subscriber_id ORDER BY month
                          ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS usage_3m_avg_gb
                FROM monthly_usage
            )
            SELECT subscriber_id, usage_oct_gb, usage_sep_gb,
                ROUND(100.0 * (usage_oct_gb - usage_sep_gb) / usage_sep_gb, 2) AS usage_change_pct,
                usage_3m_avg_gb
            FROM lagged WHERE month = '2026-10' ORDER BY subscriber_id ASC
        """
        timings: list[tuple[str, str, float]] = []
        t0 = time.perf_counter()
        pd.read_sql_query(q07_sql_text, con)
        timings.append(("sqlite", "q07", round(time.perf_counter() - t0, 6)))
        t0 = time.perf_counter()
        pd.read_sql_query(q08_sql_text, con)
        timings.append(("sqlite", "q08", round(time.perf_counter() - t0, 6)))
    finally:
        con.close()

    # Reconcile against SQLite saved CSV outputs
    t0 = time.perf_counter()
    pd_q07 = pandas_q07(subs)
    timings.append(("pandas", "q07", round(time.perf_counter() - t0, 6)))

    t0 = time.perf_counter()
    pd_q08 = pandas_q08(usage)
    timings.append(("pandas", "q08", round(time.perf_counter() - t0, 6)))

    t0 = time.perf_counter()
    dd_q07 = duckdb_q07(subs)
    timings.append(("duckdb", "q07", round(time.perf_counter() - t0, 6)))

    t0 = time.perf_counter()
    duckdb_q08(usage)
    timings.append(("duckdb", "q08", round(time.perf_counter() - t0, 6)))

    checks = [
        ("q02", "pandas", pd.read_csv(OUT_DIR / "sql_q02_plan_summary.csv"), pandas_q02(plans, subs)),
        ("q03", "pandas", pd.read_csv(OUT_DIR / "sql_q03_plan_leftjoin.csv"), pandas_q03(plans, subs)),
        ("q05", "pandas", pd.read_csv(OUT_DIR / "sql_q05_set_operations.csv"), pandas_q05(tickets)),
        ("q07", "pandas", pd.read_csv(OUT_DIR / "sql_q07_top_per_city.csv"), pd_q07),
        ("q08", "pandas", pd.read_csv(OUT_DIR / "sql_q08_usage_trend.csv"), pd_q08),
        ("q07", "duckdb", pd.read_csv(OUT_DIR / "sql_q07_top_per_city.csv"), dd_q07),
    ]

    recon_rows = []
    for query_name, engine, sql_df, other_df in checks:
        recon_rows.append(
            {
                "query": query_name,
                "engine": engine,
                "rows_sql": len(sql_df),
                "rows_other": len(other_df),
                "match": str(_dfs_match(sql_df, other_df)).lower(),
            }
        )

    with (OUT_DIR / "sql_pandas_reconciliation.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["query", "engine", "rows_sql", "rows_other", "match"])
        w.writeheader()
        w.writerows(recon_rows)

    with (OUT_DIR / "engine_comparison.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["engine", "query", "seconds"])
        w.writerows(timings)

    print("q01_unpaged_rows:", unpaged_count)
    print("reconciliation:", recon_rows)
    print("engine_comparison:", timings)


if __name__ == "__main__":
    main()
