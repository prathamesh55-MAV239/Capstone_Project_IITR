"""Chart-drawing functions for Part C (Agg backend, returning Figure objects, never saving files)."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

METROS = ["Bengaluru", "Delhi", "Hyderabad", "Mumbai"]


def chart_city_bar(tickets: pd.DataFrame) -> matplotlib.figure.Figure:
    """Bar chart of mean resolution hours across the four metro cities."""
    closed = tickets.loc[tickets["resolution_hours"].notna() & tickets["city"].isin(METROS)]
    means = closed.groupby("city")["resolution_hours"].mean().reindex(METROS)
    slowest_city = str(means.idxmax())
    slowest_val = float(means.max())
    fastest_city = str(means.idxmin())
    fastest_val = float(means.min())

    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.bar(means.index, means.values, color="#1f77b4")
    ax.set_ylim(bottom=0)
    ax.set_xlabel("Metro City")
    ax.set_ylabel("Mean Resolution Hours")
    ax.set_title(
        f"{slowest_city} Averages {slowest_val:.1f}h vs {fastest_city} {fastest_val:.1f}h Across {len(closed)} Closed Tickets"
    )
    fig.tight_layout()
    return fig


def chart_resolution_hist(tickets: pd.DataFrame) -> matplotlib.figure.Figure:
    """Histogram of closed-ticket resolution hours."""
    vals = tickets.loc[tickets["resolution_hours"].notna(), "resolution_hours"].astype(float)
    median_val = float(vals.median())
    mean_val = float(vals.mean())

    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.hist(vals, bins=25, color="#ff7f0e", edgecolor="white")
    ax.axvline(median_val, color="#222222", linestyle="--", linewidth=1.2)
    ax.set_xlabel("Resolution Hours")
    ax.set_ylabel("Ticket Count")
    ax.set_title(
        f"Closed Ticket Resolution Skewed Right: Mean {mean_val:.1f}h vs Median {median_val:.1f}h (n={len(vals)})"
    )
    fig.tight_layout()
    return fig


def chart_corr_heatmap(features: pd.DataFrame) -> matplotlib.figure.Figure:
    """Correlation heatmap over numeric subscriber feature columns."""
    num_df = features.select_dtypes(include="number").copy()
    corr = num_df.corr()
    churn_corr = corr["churned"].drop("churned") if "churned" in corr.columns else pd.Series(dtype=float)
    top_feat = str(churn_corr.abs().idxmax()) if not churn_corr.empty else "features"
    top_val = float(churn_corr[top_feat]) if not churn_corr.empty else 0.0

    fig, ax = plt.subplots(figsize=(9, 7))
    sns.heatmap(corr, ax=ax, cmap="coolwarm", center=0, vmin=-1, vmax=1, linewidths=0.4)
    ax.set_title(
        f"Feature Correlations (n={len(features)}): Strongest With Churn Is {top_feat} (r={top_val:.2f})"
    )
    fig.tight_layout()
    return fig
