# Module Contracts, Schemas, and Output Inventory

This reference companion to `BUILD_PLAN.md` lists every required module signature, SQL query specification, and all 51 required output files. Exact field-level validation rules and FAQ edge cases must be cross-checked against the full original brief and FAQ PDF once added.

---

## 1. Module & Function Contracts

| Module | Required Public Symbols / Behavior | Inputs | Outputs |
| :--- | :--- | :--- | :--- |
| `part_a_ingest.py` | `fetch_all(api, per_page=50, sleep=time.sleep) -> (rows, stats)`; reads `CARE_API_TOKEN` defaulting to `"demo-key"`; fresh-API 401 check | `mock_api.py` | `outputs/ingest_report.json` |
| `schema_check.py` | `validate_record(record, schema) -> list[tuple[str, str]]`; safe int/float parsing; order `required -> type -> min -> max -> allowed`; no normalization | Raw & cleaned records | Called by `part_a_clean.py` / standalone |
| `part_a_clean.py` | 17-step cleaning on copies; raw audit; raw & clean validation; twice-run SHA-256 check; 200-row imputation MAE experiment | `data/raw_subscribers.csv`, `data/plans.csv`, `data/monthly_usage.csv`, `part_a_ingest` | `data/clean/{subscribers,tickets,monthly_usage}.csv`, `outputs/audit_report.csv`, `outputs/validation_report.csv`, `outputs/rejected_rows.csv`, `outputs/clean_log.json`, `outputs/imputation_experiment.csv` |
| `schema.sql` | DDL for `plans`, `subscribers`, `agents`, `tickets`, `monthly_usage` with PKs, composite PK, FKs, UNIQUE, NOT NULL, defaults | — | Used by `build_db.py` |
| `build_db.py` | Idempotent DB build with `PRAGMA foreign_keys = ON` on every connection; 5 IntegrityError tests + 1 defaults test (rolled back) | `data/plans.csv`, `data/agents.csv`, `data/clean/*` | `data/care.db` (ignored), `outputs/db_counts.csv`, `outputs/constraint_tests.csv` |
| `queries.sql` | 9 queries with `-- name: <id>` headers (`q01_filter` .. `q09_features`) | `data/care.db` | Consumed by `run_queries.py` |
| `part_b_reconcile.py` | Recompute `q02,q03,q05,q07,q08` (pandas) & `q07` (DuckDB); tolerance `0.01 + 1e-9`; copy `q09` to `subscriber_features.csv`; unpaged `q01`; 6 timings | `data/care.db`, `outputs/sql_q*.csv` | `outputs/subscriber_features.csv`, `outputs/sql_pandas_reconciliation.csv`, `outputs/q01_unpaged_rows.txt`, `outputs/engine_comparison.csv` |
| `part_c_stats.py` | Closed tickets (`n=3492`); descriptives, outliers, sampling, CLT, T1–T5, CIs, error-rate simulations | `data/clean/tickets.csv`, `data/agents.csv` | `outputs/descriptives.csv`, `outputs/outliers.csv`, `outputs/sampling.csv`, `outputs/clt.json`, `outputs/hypothesis_tests.csv`, `outputs/confidence_intervals.csv`, `outputs/error_rates.csv` |
| `charts.py` | Agg backend; `chart_city_bar(tickets)`, `chart_resolution_hist(tickets)`, `chart_corr_heatmap(features)` returning `Figure` without saving | DataFrames | Tested by `tests/test_charts.py` |
| `tests/test_charts.py` | Validates titles contain a digit, bar y-min is 0, no bar legend, hist >5 bars, closes via `plt.close(fig)` | `charts.py`, clean CSVs | `outputs/pytest_charts.txt` |
| `part_d_model.py` | Exact order load; 12-col one-hot; 80/20 stratified split (`rs=42`); 11-feature leak scan; 16-model 5-fold CV; imbalance comparison; 13-threshold sweep + INR 1,000 sensitivity; LR coefs; 5-fold OOF scores | `outputs/subscriber_features.csv` | `outputs/split_and_baseline.json`, `outputs/leakage_scan.csv`, `outputs/leakage_model_comparison.csv`, `outputs/model_comparison.csv`, `outputs/imbalance_comparison.csv`, `outputs/threshold_table.csv`, `outputs/chosen_threshold.json`, `outputs/lr_coefficients.csv`, `outputs/churn_scores.csv`, `outputs/churn_scores_summary.json` |
| `contract.py` | Single `CONTRACT` dict; `clean_for_prompt(text)`, `build_prompt(text, feedback="")`, `parse(raw)`, `check(result)` | — | Imported by `part_e_extract.py` |
| `part_e_extract.py` | `extract(ticket_id, text, max_attempts)` using `mock_extract`; first 300 clean tickets; compare `1, 2, 3` attempts | `data/clean/tickets.csv`, `mock_llm.py`, `contract.py` | `outputs/extraction_tradeoff.csv`, `outputs/extraction_results.csv`, `outputs/prompt_cleaning.json`, `outputs/extraction_quality.json` |
| `rag.py` | Article (16) & window (44) chunks; `hash_embed`; `np.argsort(-sims, kind="stable")`; 6-rule prompt; 24-config grid; 4-case ablation | `data/kb_articles.csv`, `data/kb_questions.csv`, `data/guard_tests.csv`, `mock_llm.py` | `outputs/retrieval_eval.csv`, `outputs/rag_choice.json`, `outputs/prompt_ablation.csv` |
| `guards.py` | `guard(text)` (`empty -> too_long -> blocked_keyword -> repeated_chars -> allow`); `RateLimiter(10, 60).allow(timestamp)` on `(t-60, t]` | `data/guard_tests.csv` | `outputs/guard_results.csv`, `outputs/rate_limit_results.csv` |
| `app.py` | CAREOPS Streamlit console using `Path(__file__).resolve().parent`; exact widget keys/alerts; `@st.cache_resource` | `rag.py`, `guards.py`, `outputs/rag_choice.json`, summary outputs | Interactive UI |
| `tests/test_app.py` | 5 `AppTest.from_file(APP, default_timeout=30)` checks | `app.py` | `outputs/pytest_app.txt` |
| `part_e_queue.py` | 25-ticket urgency-only vs risk-aware queues from 293 accepted extractions + Part D OOF scores; explicit rank maps | `outputs/extraction_results.csv`, `data/clean/tickets.csv`, `outputs/churn_scores.csv`, `outputs/subscriber_features.csv` | `outputs/priority_queue.csv`, `outputs/queue_evaluation.json` |

---

## 2. Complete Output Inventory (51 Files)

### Part A (6 files + 3 clean datasets)
- `data/clean/subscribers.csv`
- `data/clean/tickets.csv`
- `data/clean/monthly_usage.csv`
- `outputs/ingest_report.json`
- `outputs/audit_report.csv`
- `outputs/validation_report.csv`
- `outputs/rejected_rows.csv`
- `outputs/clean_log.json`
- `outputs/imputation_experiment.csv`

### Part B (15 files)
- `outputs/db_counts.csv`
- `outputs/constraint_tests.csv`
- `outputs/sql_q01_filter.csv`
- `outputs/sql_q02_plan_summary.csv`
- `outputs/sql_q03_plan_leftjoin.csv`
- `outputs/sql_q04_idle_agents.csv`
- `outputs/sql_q05_set_operations.csv`
- `outputs/sql_q06_slow_billing_subscribers.csv`
- `outputs/sql_q07_top_per_city.csv`
- `outputs/sql_q08_usage_trend.csv`
- `outputs/sql_q09_features.csv`
- `outputs/subscriber_features.csv`
- `outputs/sql_pandas_reconciliation.csv`
- `outputs/q01_unpaged_rows.txt`
- `outputs/engine_comparison.csv`

### Part C (8 files)
- `outputs/descriptives.csv`
- `outputs/outliers.csv`
- `outputs/sampling.csv`
- `outputs/clt.json`
- `outputs/hypothesis_tests.csv`
- `outputs/confidence_intervals.csv`
- `outputs/error_rates.csv`
- `outputs/pytest_charts.txt`

### Part D (10 files)
- `outputs/split_and_baseline.json`
- `outputs/leakage_scan.csv`
- `outputs/leakage_model_comparison.csv`
- `outputs/model_comparison.csv`
- `outputs/imbalance_comparison.csv`
- `outputs/threshold_table.csv`
- `outputs/chosen_threshold.json`
- `outputs/lr_coefficients.csv`
- `outputs/churn_scores.csv`
- `outputs/churn_scores_summary.json`

### Part E (12 files)
- `outputs/extraction_tradeoff.csv`
- `outputs/extraction_results.csv`
- `outputs/prompt_cleaning.json`
- `outputs/extraction_quality.json`
- `outputs/retrieval_eval.csv`
- `outputs/rag_choice.json`
- `outputs/prompt_ablation.csv`
- `outputs/guard_results.csv`
- `outputs/rate_limit_results.csv`
- `outputs/pytest_app.txt`
- `outputs/priority_queue.csv`
- `outputs/queue_evaluation.json`

---

## 3. High-Risk Traps Checklist

1. **Part A:** `headers.get("Retry-After")` exact casing; read raw CSV with `dtype=str, keep_default_na=False`; preserve legitimate empty `cancellation_reason` and `signup_date`; cast int columns cleanly (`30` not `30.0`); validate cleaned CSV by re-reading as strings.
2. **Part B:** `PRAGMA foreign_keys = ON` on every connection; phone as `TEXT`; SQLite float division (`100.0 * SUM(churned) / COUNT(*)`); compound queries in `q05` without parenthesized `SELECT` members; `q07` `RANK`/`DENSE_RANK` order by `monthly_charges_inr DESC` only (`ROW_NUMBER` breaks ties with `subscriber_id ASC`); `q08` `LAG` before filtering to October; `q09` aggregate tickets before joining; round only `usage_change_pct`, `usage_3m_avg_gb`, and `avg_resolution_hours` in `q09`.
3. **Part C:** `T2` Welch SE with `n1 + n2 - 2` df; `T4` `df = 3`; fresh `np.random.default_rng(11)` per scenario in `error_rates.csv`; chart titles contain at least one digit; UTF-8 pytest outputs.
4. **Part D:** Fill `tickets_90d` and `high_priority_tickets` with `0` before encoding; never sort/shuffle `subscriber_features.csv`; `get_dummies` before split; fit imputer/scaler on training rows only; SMOTE on scaled training rows only; 11-row leak scan; OOF probabilities for `churn_scores.csv`.
5. **Part E:** Retry feedback before `MESSAGE:` (keep `MESSAGE:` last); stable descending sort for retrieval; exact guard evaluation order and length-as-typed check; `(t - 60, t]` sliding window; explicit rank mappings for urgency and risk band; `if __name__ == "__main__":` guards in every script; `Path(__file__).resolve().parent` in `app.py`; zero URLs anywhere.
