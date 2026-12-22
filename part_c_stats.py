"""Part C: Descriptives, outliers, sampling, CLT, hypothesis tests, CIs, and error-rate simulations."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CLEAN_DIR = DATA_DIR / "clean"
OUT_DIR = BASE_DIR / "outputs"
METROS = ["Bengaluru", "Delhi", "Hyderabad", "Mumbai"]
ALPHA = 0.05


def _city_tvd(sample_cities: pd.Series, pop_shares: pd.Series) -> float:
    sample_shares = sample_cities.value_counts(normalize=True).reindex(pop_shares.index, fill_value=0.0)
    return float(0.5 * (sample_shares - pop_shares).abs().sum())


def _write_descriptives_and_outliers(values: pd.Series) -> tuple[float, float]:
    n = int(len(values))
    mean = float(values.mean())
    median = float(values.median())
    std_sample = float(values.std(ddof=1))
    std_pop = float(values.std(ddof=0))
    skew = float(values.skew())
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1

    desc_rows = [
        ("n", n),
        ("mean", round(mean, 4)),
        ("median", round(median, 4)),
        ("std_sample", round(std_sample, 4)),
        ("std_population", round(std_pop, 4)),
        ("skew", round(skew, 4)),
        ("q1", round(q1, 4)),
        ("q3", round(q3, 4)),
    ]
    with (OUT_DIR / "descriptives.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["metric", "value"])
        w.writerows(desc_rows)

    z_scores = ((values - mean) / std_pop).abs()
    outlier_rows = [
        ("IQR", 1.0, int((values > q3 + 1.0 * iqr).sum())),
        ("IQR", 1.5, int((values > q3 + 1.5 * iqr).sum())),
        ("IQR", 3.0, int((values > q3 + 3.0 * iqr).sum())),
        ("z_score", 3, int((z_scores > 3.0).sum())),
    ]
    with (OUT_DIR / "outliers.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["method", "parameter", "count"])
        w.writerows(outlier_rows)

    return mean, std_pop


def _write_sampling_and_clt(closed: pd.DataFrame, pop_mean: float, pop_std: float) -> None:
    pop_shares = closed["city"].value_counts(normalize=True)

    srs = closed.sample(400, random_state=7)
    stratified = closed.groupby("city", group_keys=False).sample(frac=400 / len(closed), random_state=7)
    convenience = closed.sort_values(["city", "ticket_id"]).head(400)

    sampling_rows = []
    for name, sample_df in (("srs", srs), ("stratified", stratified), ("convenience", convenience)):
        mean_err = abs(float(sample_df["resolution_hours"].mean()) - pop_mean)
        tvd = _city_tvd(sample_df["city"], pop_shares)
        sampling_rows.append((name, len(sample_df), round(mean_err, 4), round(tvd, 4)))

    with (OUT_DIR / "sampling.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["method", "n", "mean_error", "city_tvd"])
        w.writerows(sampling_rows)

    # CLT simulation
    values = closed["resolution_hours"].to_numpy(dtype=float)
    rng = np.random.default_rng(42)
    sample_means = np.array([rng.choice(values, size=50, replace=True).mean() for _ in range(500)])
    empirical_sd = float(sample_means.std(ddof=1))
    theoretical_se = float(pop_std / math.sqrt(50))
    clt = {
        "empirical_sd_of_means": round(empirical_sd, 4),
        "theoretical_se": round(theoretical_se, 4),
        "ratio": round(empirical_sd / theoretical_se, 4),
        "skew_of_means": round(float(pd.Series(sample_means).skew()), 4),
        "skew_of_population": round(float(closed["resolution_hours"].skew()), 4),
    }
    (OUT_DIR / "clt.json").write_text(json.dumps(clt, indent=2) + "\n", encoding="utf-8")


def _decision(p_value: float) -> str:
    return "reject_H0" if p_value < ALPHA else "fail_to_reject_H0"


def _write_hypothesis_tests(closed: pd.DataFrame, agents: pd.DataFrame) -> None:
    vals = closed["resolution_hours"].to_numpy(dtype=float)
    rows = []

    # T1: one-sample t-test, H0 mean = 24
    n1 = len(vals)
    t1 = float((np.mean(vals) - 24.0) / (np.std(vals, ddof=1) / np.sqrt(n1)))
    df1 = n1 - 1
    p1 = float(2.0 * stats.t.sf(abs(t1), df1))
    rows.append(("T1", "One-sample t-test: mean resolution hours vs 24h", round(t1, 4), df1, p1, _decision(p1)))

    # T2: weekday vs weekend (Welch SE with n1 + n2 - 2 df as specified)
    dow = pd.to_datetime(closed["created_at"]).dt.dayofweek
    weekday = closed.loc[dow < 5, "resolution_hours"].to_numpy(dtype=float)
    weekend = closed.loc[dow >= 5, "resolution_hours"].to_numpy(dtype=float)
    se2 = np.sqrt(np.var(weekday, ddof=1) / len(weekday) + np.var(weekend, ddof=1) / len(weekend))
    t2 = float((np.mean(weekday) - np.mean(weekend)) / se2)
    df2 = len(weekday) + len(weekend) - 2
    p2 = float(2.0 * stats.t.sf(abs(t2), df2))
    rows.append(("T2", "Two-sample t-test: weekday vs weekend resolution hours", round(t2, 4), df2, p2, _decision(p2)))

    # T3: paired t-test on agents hours_before - hours_after
    diffs = (agents["hours_before"] - agents["hours_after"]).to_numpy(dtype=float)
    n3 = len(diffs)
    t3 = float(np.mean(diffs) / (np.std(diffs, ddof=1) / np.sqrt(n3)))
    df3 = n3 - 1
    p3 = float(2.0 * stats.t.sf(abs(t3), df3))
    rows.append(("T3", "Paired t-test: agent hours_before minus hours_after", round(t3, 4), df3, p3, _decision(p3)))

    # T4: one-way ANOVA across 4 metro cities (write between-groups df = 3)
    metro_df = closed.loc[closed["city"].isin(METROS)].copy()
    groups = [metro_df.loc[metro_df["city"] == c, "resolution_hours"].to_numpy(dtype=float) for c in METROS]
    f_stat, p4 = stats.f_oneway(*groups)
    rows.append(("T4", "One-way ANOVA: resolution hours across 4 metro cities", round(float(f_stat), 4), len(METROS) - 1, float(p4), _decision(float(p4))))

    # T5: chi-square test of independence (4 metro cities x channel)
    ct = pd.crosstab(metro_df["city"], metro_df["channel"])
    chi2_stat, p5, dof5, _ = stats.chi2_contingency(ct)
    rows.append(("T5", "Chi-square independence: metro city vs channel", round(float(chi2_stat), 4), int(dof5), float(p5), _decision(float(p5))))

    with (OUT_DIR / "hypothesis_tests.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["test_id", "description", "statistic", "df", "p_value", "decision"])
        w.writerows(rows)


def _write_cis_and_error_rates(closed: pd.DataFrame) -> None:
    ci_rows = []
    for city in METROS:
        vals = closed.loc[closed["city"] == city, "resolution_hours"].to_numpy(dtype=float)
        n = len(vals)
        mean = float(np.mean(vals))
        sd = float(np.std(vals, ddof=1))
        t_crit = float(stats.t.ppf(0.975, n - 1))
        half = t_crit * sd / math.sqrt(n)
        ci_rows.append((city, n, round(mean, 4), round(mean - half, 4), round(mean + half, 4)))

    with (OUT_DIR / "confidence_intervals.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["city", "n", "mean", "ci_low", "ci_high"])
        w.writerows(ci_rows)

    base_vals = closed["resolution_hours"].to_numpy(dtype=float)
    base_mean = float(np.mean(base_vals))
    err_rows = []
    for true_mean, sample_size in [(24, 40), (28, 40), (24, 160), (28, 160)]:
        shifted = base_vals - base_mean + float(true_mean)
        rng = np.random.default_rng(11)
        t_crit = float(stats.t.ppf(0.975, sample_size - 1))
        rejects = 0
        for _ in range(2000):
            sample = rng.choice(shifted, size=sample_size, replace=True)
            sd = float(np.std(sample, ddof=1))
            t_stat = (float(np.mean(sample)) - 24.0) / (sd / math.sqrt(sample_size))
            if abs(t_stat) > t_crit:
                rejects += 1
        err_rows.append((true_mean, sample_size, round(rejects / 2000.0, 4)))

    with (OUT_DIR / "error_rates.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["true_mean", "sample_size", "rejection_rate"])
        w.writerows(err_rows)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tickets = pd.read_csv(CLEAN_DIR / "tickets.csv")
    closed = tickets.loc[tickets["resolution_hours"].notna()].copy().reset_index(drop=True)
    agents = pd.read_csv(DATA_DIR / "agents.csv")

    pop_mean, pop_std = _write_descriptives_and_outliers(closed["resolution_hours"])
    _write_sampling_and_clt(closed, pop_mean, pop_std)
    _write_hypothesis_tests(closed, agents)
    _write_cis_and_error_rates(closed)
    print(f"Part C complete: {len(closed)} closed tickets analyzed.")


if __name__ == "__main__":
    main()
