"""Part D: Churn modeling, leakage detection, CV comparison, imbalance handling, and rupee thresholding."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd
from imblearn.over_sampling import SMOTE
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict, cross_validate, train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "outputs"
FEATURES_PATH = OUT_DIR / "subscriber_features.csv"

SEED = 42
NUMERIC_FEATURES = [
    "tenure_months",
    "monthly_charges_inr",
    "support_calls_30d",
    "autopay",
    "tickets_90d",
    "avg_resolution_hours",
    "high_priority_tickets",
    "usage_change_pct",
    "usage_3m_avg_gb",
]
CAT_FEATURES = ["line", "contract"]
CANDIDATES = NUMERIC_FEATURES + CAT_FEATURES

CONTACT_COST_INR = 500
RETENTION_RATE = 0.35
RETAINED_VALUE_INR = 4800
THRESHOLDS = [round(0.10 + 0.05 * i, 2) for i in range(13)]


def _net_value(tp: int, fp: int, contact_cost: int = CONTACT_COST_INR) -> float:
    return tp * RETENTION_RATE * RETAINED_VALUE_INR - (tp + fp) * contact_cost


def _build_models() -> dict[str, object]:
    return {
        "lr": LogisticRegression(max_iter=1000, random_state=SEED),
        "knn_k3": KNeighborsClassifier(n_neighbors=3),
        "knn_k5": KNeighborsClassifier(n_neighbors=5),
        "knn_k7": KNeighborsClassifier(n_neighbors=7),
        "knn_k9": KNeighborsClassifier(n_neighbors=9),
        "knn_k11": KNeighborsClassifier(n_neighbors=11),
        "knn_k7_manhattan": KNeighborsClassifier(n_neighbors=7, p=1),
        "dt_entropy": DecisionTreeClassifier(criterion="entropy", random_state=SEED),
        "dt_gini": DecisionTreeClassifier(criterion="gini", random_state=SEED),
        "dt_entropy_d4": DecisionTreeClassifier(criterion="entropy", max_depth=4, random_state=SEED),
        "rf_10": RandomForestClassifier(n_estimators=10, random_state=SEED),
        "rf_20": RandomForestClassifier(n_estimators=20, random_state=SEED),
        "rf_50": RandomForestClassifier(n_estimators=50, random_state=SEED),
        "rf_100": RandomForestClassifier(n_estimators=100, random_state=SEED),
        "gb_lr0.1": GradientBoostingClassifier(learning_rate=0.1, max_depth=3, n_estimators=100, random_state=SEED),
        "gb_lr0.5": GradientBoostingClassifier(learning_rate=0.5, max_depth=3, n_estimators=100, random_state=SEED),
    }


def _direction_free_auc(y_true: np.ndarray, values: np.ndarray) -> float:
    auc = float(roc_auc_score(y_true, values))
    return max(auc, 1.0 - auc)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Preserve exact subscriber_id file order without sorting or shuffling.
    df = pd.read_csv(FEATURES_PATH)
    df["tickets_90d"] = df["tickets_90d"].fillna(0)
    df["high_priority_tickets"] = df["high_priority_tickets"].fillna(0)

    X = pd.get_dummies(df[CANDIDATES], columns=CAT_FEATURES, drop_first=True).astype(float)
    y = df["churned"].astype(int).to_numpy()

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=SEED, stratify=y
    )

    lazy_preds = np.zeros_like(y_test)
    split_info = {
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "train_churners": int(y_train.sum()),
        "test_churners": int(y_test.sum()),
        "lazy_accuracy": round(float(accuracy_score(y_test, lazy_preds)), 4),
        "lazy_recall": round(float(recall_score(y_test, lazy_preds, zero_division=0)), 4),
    }

    # 2. Leakage scan (11 features: 9 numeric + 2 leak candidates)
    scan_df = df[NUMERIC_FEATURES + ["retention_offer_declined"]].copy()
    scan_df["avg_resolution_hours"] = scan_df["avg_resolution_hours"].fillna(
        scan_df["avg_resolution_hours"].median()
    )
    scan_df["cancellation_reason"] = (df["cancellation_reason"].fillna("").astype(str).str.strip() != "").astype(int)

    leak_rows = []
    for col in NUMERIC_FEATURES + ["retention_offer_declined", "cancellation_reason"]:
        score = _direction_free_auc(y, scan_df[col].astype(float).to_numpy())
        leak_rows.append((col, round(score, 4), str(score >= 0.90).lower()))
    leak_rows.sort(key=lambda r: r[1], reverse=True)

    with (OUT_DIR / "leakage_scan.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["feature", "single_feature_auc", "flagged"])
        w.writerows(leak_rows)

    # Leakage model comparison
    X_leak = X.copy()
    X_leak["retention_offer_declined"] = df["retention_offer_declined"].astype(float)
    X_leak["cancellation_reason_present"] = (df["cancellation_reason"].fillna("").astype(str).str.strip() != "").astype(float)
    X_leak_tr, X_leak_te, _, _ = train_test_split(X_leak, y, test_size=0.2, random_state=SEED, stratify=y)

    comp_rows = []
    for variant, Xtr, Xte in (("clean", X_train, X_test), ("with_leaks", X_leak_tr, X_leak_te)):
        pipe = make_pipeline(
            SimpleImputer(strategy="median"),
            StandardScaler(),
            LogisticRegression(max_iter=1000, random_state=SEED),
        )
        pipe.fit(Xtr, y_train)
        probs = pipe.predict_proba(Xte)[:, 1]
        auc = float(roc_auc_score(y_test, probs))
        coefs = np.abs(pipe.named_steps["logisticregression"].coef_[0])
        largest = float(coefs.max())
        others = np.delete(coefs, int(np.argmax(coefs)))
        med_other = float(np.median(others))
        comp_rows.append((variant, round(auc, 4), round(largest, 4), round(med_other, 4)))

    with (OUT_DIR / "leakage_model_comparison.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["variant", "test_auc", "largest_abs_coefficient", "median_abs_other_coefficients"])
        w.writerows(comp_rows)

    # 3. 16-model 5-fold StratifiedKFold CV comparison
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    model_rows = []
    for name, model in _build_models().items():
        pipe = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), model)
        res = cross_validate(
            pipe,
            X_train,
            y_train,
            cv=cv,
            scoring=["f1", "roc_auc", "accuracy"],
            return_train_score=True,
        )
        f1_mean = float(np.mean(res["test_f1"]))
        f1_std = float(np.std(res["test_f1"], ddof=1))
        auc_mean = float(np.mean(res["test_roc_auc"]))
        auc_std = float(np.std(res["test_roc_auc"], ddof=1))
        acc_mean = float(np.mean(res["test_accuracy"]))
        tr_acc_mean = float(np.mean(res["train_accuracy"]))
        fit_sec_mean = float(np.mean(res["fit_time"]))
        model_rows.append(
            (
                name,
                round(f1_mean, 4),
                round(f1_std, 4),
                round(auc_mean, 4),
                round(auc_std, 4),
                round(auc_mean - 2 * auc_std, 4),
                round(auc_mean + 2 * auc_std, 4),
                round(acc_mean, 4),
                round(tr_acc_mean, 4),
                round(fit_sec_mean, 4),
            )
        )

    with (OUT_DIR / "model_comparison.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(
            [
                "model",
                "cv_f1_mean",
                "cv_f1_std",
                "cv_auc_mean",
                "cv_auc_std",
                "cv_auc_low",
                "cv_auc_high",
                "cv_accuracy_mean",
                "train_accuracy_mean",
                "fit_seconds_mean",
            ]
        )
        w.writerows(model_rows)

    # 4. Imbalance handling comparison on scaled training rows
    imputer = SimpleImputer(strategy="median")
    scaler = StandardScaler()
    X_tr_scaled = scaler.fit_transform(imputer.fit_transform(X_train))
    X_te_scaled = scaler.transform(imputer.transform(X_test))

    smote = SMOTE(random_state=SEED)
    X_tr_smote, y_tr_smote = smote.fit_resample(X_tr_scaled, y_train)
    split_info["smote_train_rows"] = int(len(X_tr_smote))
    split_info["smote_train_churners"] = int(y_tr_smote.sum())
    (OUT_DIR / "split_and_baseline.json").write_text(json.dumps(split_info, indent=2) + "\n", encoding="utf-8")

    lr_none = LogisticRegression(max_iter=1000, random_state=SEED).fit(X_tr_scaled, y_train)
    lr_bal = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=SEED).fit(X_tr_scaled, y_train)
    lr_smote = LogisticRegression(max_iter=1000, random_state=SEED).fit(X_tr_smote, y_tr_smote)

    imb_rows = []
    for strat_name, clf in (
        ("none", lr_none),
        ("class_weight_balanced", lr_bal),
        ("smote", lr_smote),
    ):
        probs = clf.predict_proba(X_te_scaled)[:, 1]
        preds = (probs >= 0.5).astype(int)
        imb_rows.append(
            (
                strat_name,
                round(float(accuracy_score(y_test, preds)), 4),
                round(float(precision_score(y_test, preds, zero_division=0)), 4),
                round(float(recall_score(y_test, preds, zero_division=0)), 4),
                round(float(f1_score(y_test, preds, zero_division=0)), 4),
                round(float(roc_auc_score(y_test, probs)), 4),
            )
        )

    with (OUT_DIR / "imbalance_comparison.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["strategy", "accuracy", "precision", "recall", "f1", "roc_auc"])
        w.writerows(imb_rows)

    # 5. Threshold sweep using plain LR test probabilities
    test_probs = lr_none.predict_proba(X_te_scaled)[:, 1]
    thr_rows = []
    doubled_rows = []
    for t in THRESHOLDS:
        preds = (test_probs >= t).astype(int)
        tp = int(((preds == 1) & (y_test == 1)).sum())
        fp = int(((preds == 1) & (y_test == 0)).sum())
        fn = int(((preds == 0) & (y_test == 1)).sum())
        prec = float(precision_score(y_test, preds, zero_division=0))
        rec = float(recall_score(y_test, preds, zero_division=0))
        f1 = float(f1_score(y_test, preds, zero_division=0))
        nv = _net_value(tp, fp, CONTACT_COST_INR)
        nv_double = _net_value(tp, fp, CONTACT_COST_INR * 2)
        thr_rows.append((t, tp, fp, fn, round(prec, 4), round(rec, 4), round(f1, 4), round(nv, 2)))
        doubled_rows.append((t, nv_double))

    with (OUT_DIR / "threshold_table.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["threshold", "tp", "fp", "fn", "precision", "recall", "f1", "net_value_inr"])
        w.writerows(thr_rows)

    # Tie-break: lower threshold
    best_nv_row = max(thr_rows, key=lambda r: (r[7], -r[0]))
    best_f1_row = max(thr_rows, key=lambda r: (r[6], -r[0]))
    best_double = max(doubled_rows, key=lambda r: (r[1], -r[0]))

    chosen_t = float(best_nv_row[0])
    chosen_json = {
        "threshold": chosen_t,
        "net_value_inr": best_nv_row[7],
        "f1_optimal_threshold": float(best_f1_row[0]),
        "net_value_at_f1_optimal_inr": best_f1_row[7],
    }
    (OUT_DIR / "chosen_threshold.json").write_text(json.dumps(chosen_json, indent=2) + "\n", encoding="utf-8")

    # 6. Standardized LR coefficients & 5-fold OOF churn scores
    with (OUT_DIR / "lr_coefficients.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["feature", "coefficient"])
        for feat, coef in zip(X.columns, lr_none.coef_[0]):
            w.writerow([feat, round(float(coef), 4)])

    oof_pipe = make_pipeline(
        SimpleImputer(strategy="median"),
        StandardScaler(),
        LogisticRegression(max_iter=1000, random_state=SEED),
    )
    oof_probs = cross_val_predict(oof_pipe, X, y, cv=cv, method="predict_proba")[:, 1]
    oof_auc = float(roc_auc_score(y, oof_probs))

    def _band(p: float) -> str:
        if p >= chosen_t:
            return "High"
        if p >= chosen_t / 2.0:
            return "Medium"
        return "Low"

    scores_df = pd.DataFrame(
        {
            "subscriber_id": df["subscriber_id"],
            "churn_probability": np.round(oof_probs, 4),
            "risk_band": [_band(float(p)) for p in np.round(oof_probs, 4)],
        }
    )
    scores_df.to_csv(OUT_DIR / "churn_scores.csv", index=False)

    tmp = scores_df.copy()
    tmp["churned"] = y
    rows_per_band = {b: int((tmp["risk_band"] == b).sum()) for b in ("High", "Medium", "Low")}
    churn_rate_per_band = {
        b: round(float(tmp.loc[tmp["risk_band"] == b, "churned"].mean()), 4)
        for b in ("High", "Medium", "Low")
    }
    summary = {
        "oof_roc_auc": round(oof_auc, 4),
        "threshold": chosen_t,
        "rows_per_band": rows_per_band,
        "churn_rate_per_band": churn_rate_per_band,
    }
    (OUT_DIR / "churn_scores_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print("split_and_baseline:", json.dumps(split_info))
    print("chosen_threshold:", json.dumps(chosen_json))
    print("doubled_cost_best:", best_double)
    print("churn_scores_summary:", json.dumps(summary))


if __name__ == "__main__":
    main()
