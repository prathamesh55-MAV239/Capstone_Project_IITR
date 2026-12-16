# Airtel Care and Retention Desk — Master Build Plan

> **Planning Artifact Note:** This document and `docs/MODULE_SPECS.md` define the execution plan, module contracts, gates, and audit checklist derived from the project Master Build Prompt. Before final grading submission, review whether temporary planning docs should be archived or removed so the root matches the prescribed deliverable tree.

---

## 1. Current Status & Blocking Prerequisites

Before writing or running pipeline code, the following inputs must be present in the workspace (`D:\Capstone_Project_IITR`):

### Missing Required Verbatim Starter Files
1. `generate_data.py` — synthetic data generator (must print `2450 3582 8 30 16 40 14` and write 8 files under `data/`).
2. `mock_api.py` — paginated ticket API stand-in (429 rate limits, timeout, 401 auth failure, overlapping pages).
3. `mock_llm.py` — deterministic extraction (`mock_extract`), lexical embedding (`hash_embed`), and QA (`mock_answer`) stand-in.
4. `run_queries.py` — runner executing the 9 named queries in `queries.sql` against `data/care.db`.

### Missing Reference Documents
1. **Complete original capstone brief** — needed to verify exact field-level schema rules (`schema_check.py`), raw audit counting definitions, SQL CTE wording, confidence interval tolerances, chart test assertions, KB evaluation rules, and the exact wording of README questions `A-1` through `E-4`.
2. **FAQ PDF** — *Capstone Project FAQs — IIT Roorkee E&ICT Academy, Airtel Care and Retention Desk* for edge cases and test expectations.

### Environment Snapshot (Checked Locally)
- **Branch:** `main` (default branch)
- **Python:** `3.14.7` (satisfies Python 3.12+ requirement)
- **Already installed globally:** `numpy==2.5.4`, `pandas==3.1.0`, `requests==2.34.2`, `streamlit==1.66.1`
- **Not yet installed:** `scipy`, `scikit-learn`, `imbalanced-learn`, `duckdb`, `matplotlib`, `seaborn`, `pytest`
- **Reference target pins (verify compatibility in `.venv` and pin actual installed versions in `requirements.txt`):**
  `pandas==3.1.1`, `numpy==2.5.5`, `scipy==1.18.1`, `scikit-learn==1.9.1`, `imbalanced-learn==0.14.2`, `duckdb==2.0.1`, `matplotlib==3.11.2`, `seaborn==0.13.2`, `streamlit==1.67.0`, `requests==2.34.2`, `pytest==9.2.0`

---

## 2. Non-Negotiable Engineering Rules

1. **Single public repo, single branch `main`:** No other branches, no external links anywhere inside the repo, no deployed app/notebook/tunnel URLs.
2. **Offline reproducibility:** Every required script, model, retrieval step, guard, test, and Streamlit console must run completely offline with zero API keys or network calls.
3. **Verbatim files untouched:** Never modify, reformat, or alter constants in `generate_data.py`, `mock_api.py`, `mock_llm.py`, or `run_queries.py`.
4. **Code-generated numbers only:** Never hand-type metrics into `outputs/` or `README.md`. Derived values quoted in `README.md` (including doubled-cost scenario INR 1,000) must be computed by committed code.
5. **No images or binaries:** Never commit PNG/JPG/PDF/PPTX/screenshots/video/audio or `data/care.db`. Commit `data/clean/` and all required files under `outputs/`.
6. **Currency formatting:** Always write money as `INR` or `Rupees` (e.g., `INR 1,500`), never with a dollar sign.
7. **Security:** `.env`, `data/care.db`, `__pycache__/`, `.venv/` are in `.gitignore`. Read `CARE_API_TOKEN` via `os.environ.get("CARE_API_TOKEN", "demo-key")` and never print or log it.
8. **Windows PowerShell encoding trap:** Standard `>` redirection in Windows PowerShell 5.1 writes UTF-16. When capturing `pytest` outputs to `outputs/pytest_charts.txt` and `outputs/pytest_app.txt`, ensure clean UTF-8 output (e.g., `Out-File -Encoding utf8` or Python capture) and verify readability.

---

## 3. Target Repository Layout

```text
Capstone_Project_IITR/
├── README.md
├── requirements.txt
├── .gitignore                 # Created
├── pytest.ini                 # Created
├── generate_data.py           # Verbatim starter (pending)
├── mock_api.py                # Verbatim starter (pending)
├── mock_llm.py                # Verbatim starter (pending)
├── run_queries.py             # Verbatim starter (pending)
├── part_a_ingest.py
├── schema_check.py
├── part_a_clean.py
├── schema.sql
├── build_db.py
├── queries.sql
├── part_b_reconcile.py
├── part_c_stats.py
├── charts.py
├── part_d_model.py
├── contract.py
├── part_e_extract.py
├── rag.py
├── guards.py
├── app.py
├── part_e_queue.py
├── tests/
│   ├── test_charts.py
│   └── test_app.py
├── data/
│   ├── (8 generated files, committed)
│   └── clean/
│       ├── subscribers.csv
│       ├── tickets.csv
│       └── monthly_usage.csv
└── outputs/
    └── (All 51 required generated CSV/JSON/TXT artifacts)
```

---

## 4. Phased Build Plan & Gates

### Phase 0 — Environment & Starter Verification
- **Tasks:**
  1. Place verbatim `generate_data.py`, `mock_api.py`, `mock_llm.py`, `run_queries.py` in repo root and verify hashes/contents against brief.
  2. Create `.venv`, install dependencies, verify compatibility with Python 3.14.7 (or Python 3.12+), and freeze exact versions into `requirements.txt`.
  3. Confirm `.gitignore` and `pytest.ini` (`pythonpath = .`) are committed.
  4. Run `python generate_data.py`.
- **Gate 0:**
  - Exact stdout: `2450 3582 8 30 16 40 14`
  - Exactly 8 files generated under `data/`: `raw_subscribers.csv`, `plans.csv`, `agents.csv`, `monthly_usage.csv`, `ticket_store.json`, `kb_articles.csv`, `kb_questions.csv`, `guard_tests.csv`.

### Phase 1 — Part A: Ingest, Audit, Validate & Clean (18 Marks)
- **Files:** `part_a_ingest.py`, `schema_check.py`, `part_a_clean.py`
- **Build Sequence:**
  1. `part_a_ingest.py`: Implement `fetch_all(api, per_page=50, sleep=time.sleep)` returning `(rows, stats)` with `Authorization: Bearer <token>`, `Retry-After` header parsing, exponential backoff `(1, 2, 4, ...)` on 429 fallback and `Timeout`, max 5 consecutive failures per page, immediate `RuntimeError` on 400/401, first-seen `ticket_id` deduplication, and `outputs/ingest_report.json` (plus separate fresh-API 401 auth test).
  2. `schema_check.py`: Implement `validate_record(record, schema)` returning `(field, rule)` pairs (`required` -> `type` -> `min` -> `max` -> `allowed`, zero internal normalization).
  3. `part_a_clean.py`:
     - Raw audit (`dtype=str`, `keep_default_na=False`) -> `outputs/audit_report.csv` (14 checks in exact order).
     - Validation on raw and cleaned (stringified) records -> `outputs/validation_report.csv`.
     - 17-step cleaning pipeline in exact order -> `data/clean/subscribers.csv` (19 exact columns, integer casting for `tenure_months`, `support_calls_30d`, `retention_offer_declined`, `churned`).
     - Clean tickets -> `data/clean/tickets.csv`; clean usage -> `data/clean/monthly_usage.csv`.
     - Rejected rows -> `outputs/rejected_rows.csv`.
     - Run full cleaning pipeline twice in-process and log `sha256_run1 == sha256_run2` -> `outputs/clean_log.json`.
     - Run imputation experiment (`random.Random(7).sample(range(n), 200)`) -> `outputs/imputation_experiment.csv`.
- **Gate A:**
  - Ingest: `3594` raw rows, `3582` unique, `12` duplicates, `83` API calls, `72` data pages, `9` x 429, `1` timeout, `19` simulated wait seconds, auth `401` (`retried=false`).
  - Clean counts: `2,388` subscribers (`331` churned, `1,059` autopay Yes), `3,568` tickets (`76` open), `14,328` usage rows, `98` rejected (`12` subs, `14` tickets, `72` usage).
  - Validation: `1,255` raw rows with violations; `0` clean rows with violations.
  - Determinism: `sha256_run1 == sha256_run2`.
  - Imputation MAE: `global_mean >= 150` (~194.38), `global_median >= 150` (~187.15), `plan_median <= 80` (~50.25).

### Phase 2 — Part B: SQLite Database & SQL Analytics (18 Marks)
- **Files:** `schema.sql`, `build_db.py`, `queries.sql`, `part_b_reconcile.py`
- **Build Sequence:**
  1. `schema.sql`: 5 tables (`plans`, `subscribers`, `agents`, `tickets`, `monthly_usage`) with PKs, composite PK `(subscriber_id, month)`, FKs, `NOT NULL` constraints (exceptions: `signup_date`, `cancellation_reason`, `resolution_hours`), `UNIQUE(phone)`, `UNIQUE(plan_name)`, defaults (`country='India'`, `support_calls_30d=0`), integer `autopay` (`1`/`0`), phone as `TEXT`.
  2. `build_db.py`: Idempotent rebuild of `data/care.db` with `PRAGMA foreign_keys = ON` on every connection; export `outputs/db_counts.csv`; execute 5 `IntegrityError` constraint tests + 1 defaults test inside rolled-back transactions -> `outputs/constraint_tests.csv`.
  3. `queries.sql`: Exact `-- name: <query_name>` blocks for `q01_filter` through `q09_features`.
  4. Execute `python run_queries.py` -> `outputs/sql_q01_*.csv` .. `outputs/sql_q09_*.csv`.
  5. `part_b_reconcile.py`: Copy `q09` to `outputs/subscriber_features.csv`; verify unpaged `q01` count (`outputs/q01_unpaged_rows.txt`); recompute `q02`, `q03`, `q05`, `q07`, `q08` in pandas and `q07` in DuckDB with tolerance `0.01 + 1e-9` (explaining SQLite half-away-from-zero vs pandas half-to-even rounding at top of file) -> `outputs/sql_pandas_reconciliation.csv`; measure real execution timings for SQLite, pandas, DuckDB on `q07` and `q08` -> `outputs/engine_comparison.csv`.
- **Gate B:**
  - Counts: `8 / 2388 / 30 / 3568 / 14328`.
  - Constraint tests: 5 `raised=true`, 1 defaults `raised=false` (`country=India;support_calls_30d=0`).
  - `q01`: `10` paged rows (`31` unpaged); `q02`: `7`; `q03`: `8` (includes `P08`); `q04`: idle agent `A30` only; `q05`: `1501 / 1261 / 240 / 642`; `q06`: `5`; `q07`: `24`; `q08` & `q09`: `2,388` rows (`15` cols, `331` churned).
  - Reconciliation: `6/6` rows `match=true`; `6` timing rows recorded.

### Phase 3 — Part C: Statistical Evidence & Chart Testing (14 Marks)
- **Files:** `part_c_stats.py`, `charts.py`, `tests/test_charts.py`
- **Build Sequence:**
  1. `part_c_stats.py` (closed tickets only where `resolution_hours` is non-empty, `n=3492`):
     - Descriptives (`ddof=1`, `ddof=0`, pandas skew) -> `outputs/descriptives.csv`.
     - Upper-fence outliers (IQR 1.0, 1.5, 3.0; pop z-score > 3) -> `outputs/outliers.csv`.
     - Sampling (SRS `n=400, random_state=7`, Stratified `groupby("city").sample(frac=400/len(df), random_state=7)`, Convenience first 400 sorted by `city, ticket_id`) -> `outputs/sampling.csv`.
     - CLT (500 samples of size 50 with replacement, `default_rng(42)`) -> `outputs/clt.json`.
     - 5 hypothesis tests (`T1`–`T5`, NumPy t-formulas + SciPy p-values/ANOVA/chi-square) -> `outputs/hypothesis_tests.csv`.
     - 95% t-CIs for Bengaluru, Delhi, Hyderabad, Mumbai -> `outputs/confidence_intervals.csv`.
     - Error rates & power simulation (2,000 studies per `(24,40)`, `(28,40)`, `(24,160)`, `(28,160)` with fresh `default_rng(11)` per scenario) -> `outputs/error_rates.csv`.
  2. `charts.py`: Agg backend, no file saving, `chart_city_bar(tickets)`, `chart_resolution_hist(tickets)`, `chart_corr_heatmap(features)` returning matplotlib `Figure` objects; titles include at least one digit; bar y-axis starts at 0 and has no legend; histogram has >5 bars.
  3. `tests/test_charts.py`: Assert all chart contracts and close every figure with `plt.close(fig)`. Save UTF-8 `pytest -q tests/test_charts.py` output to `outputs/pytest_charts.txt`.
- **Gate C:**
  - `3,492` closed tickets; mean `26.07`, median `21.9`, std_sample `16.71`, std_pop `16.70`, skew `2.06`, q1 `14.9`, q3 `32.9`.
  - Outliers: `254 / 160 / 34 / 64`.
  - Convenience mean error `>= 2.0` and TVD `>= 0.8`; Stratified TVD `<= 0.01`.
  - CLT theoretical SE ~ `2.36`.
  - Hypothesis tests: `T1=7.30 (df=3491, reject)`, `T2=-1.34 (df=3490, fail)`, `T3=4.82 (df=29, reject)`, `T4=12.38 (df=3, reject)`, `T5=42.39 (df=6, reject)`.
  - `outputs/pytest_charts.txt` passes cleanly.

### Phase 4 — Part D: Churn Modelling, Leakage & Thresholding (28 Marks)
- **File:** `part_d_model.py`
- **Build Sequence:**
  1. Load `outputs/subscriber_features.csv` preserving exact row order (never sort/shuffle). Fill `tickets_90d` and `high_priority_tickets` with `0`. Encode `line` and `contract` via `pd.get_dummies(..., drop_first=True).astype(float)` (12 features).
  2. Split `train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)` -> `outputs/split_and_baseline.json`.
  3. Leakage scan across 11 features (9 numeric + `retention_offer_declined` + binary `cancellation_reason`, median-imputing `avg_resolution_hours`) + LR clean vs leaky comparison -> `outputs/leakage_scan.csv`, `outputs/leakage_model_comparison.csv`.
  4. 5-fold `StratifiedKFold(5, shuffle=True, random_state=42)` CV comparison of all 16 model configs with `make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), model)` -> `outputs/model_comparison.csv`.
  5. Imbalance comparison (none, `class_weight="balanced"`, `SMOTE(random_state=42)` on scaled training rows only) evaluated on 478 test rows at 0.5 -> `outputs/imbalance_comparison.csv`.
  6. 13-point threshold sweep (0.10 to 0.70 step 0.05) using plain LR test probabilities (`net_value_inr = tp * 0.35 * 4800 - (tp + fp) * 500`, plus doubled-cost INR 1,000 scenario for README evidence) -> `outputs/threshold_table.csv`, `outputs/chosen_threshold.json`.
  7. Standardized LR coefficients -> `outputs/lr_coefficients.csv`; 5-fold OOF `cross_val_predict` probabilities rounded to 4 decimals + `High`/`Medium`/`Low` risk bands -> `outputs/churn_scores.csv`, `outputs/churn_scores_summary.json`.
- **Gate D:**
  - Split `1910 / 478`, churners `265 / 66`, lazy accuracy ~ `0.8619`.
  - Leakage scan `11` rows (`retention_offer_declined` ~ `0.923`, `cancellation_reason` `1.000`); clean test AUC `0.84–0.88`; leaky test AUC `>= 0.99`.
  - `16` model rows; SMOTE `3290` rows / `1645` churners.
  - Threshold `0.25–0.35` (ref `0.30`, net `INR 27,160` within `1,500`).
  - OOF AUC `0.85–0.89`; `2,388` score rows with monotonic High > Medium > Low churn gradient.

### Phase 5 — Part E: Extraction, RAG, Guards, Console & Queue (22 Marks)
*(Note: E1–E4 depend only on Part A clean data and `mock_llm.py`; only E5 depends on Part D `outputs/churn_scores.csv`.)*
- **Files:** `contract.py`, `part_e_extract.py`, `rag.py`, `guards.py`, `app.py`, `tests/test_app.py`, `part_e_queue.py`
- **Build Sequence:**
  1. **E1 (`contract.py`, `part_e_extract.py`):** Single centralized `CONTRACT` dict used for prompt generation & validation; `clean_for_prompt`, `build_prompt` (feedback before `MESSAGE:`, `MESSAGE:` always last), strict `parse` (`json.loads`, no repair, reject markdown fences), `check`; run first 300 tickets for `max_attempts` in `(1, 2, 3)` -> `outputs/extraction_tradeoff.csv`, `outputs/extraction_results.csv` (`max_attempts=2`), `outputs/prompt_cleaning.json`, `outputs/extraction_quality.json`.
  2. **E2 (`rag.py`):** Article (16 chunks) vs Window (20-word, step 10, start `< len(words) - 10`, 44 chunks) using `hash_embed` and stable descending sort `np.argsort(-sims, kind="stable")`; 6-rule system prompt with exact mandatory sentences; evaluate 24 `(strategy, k, threshold)` configs on 40 KB questions -> `outputs/retrieval_eval.csv`; select optimal zero-wrong config -> `outputs/rag_choice.json`; prompt ablation on G04/G05/G06/G12 -> `outputs/prompt_ablation.csv`.
  3. **E3 (`guards.py`):** `guard(text)` in exact order (`empty` -> `too_long` (>300 typed) -> `blocked_keyword` -> `repeated_chars` (>=8 consecutive) -> `allow`) -> `outputs/guard_results.csv`; `RateLimiter(10, 60)` checking `(t-60, t]` -> `outputs/rate_limit_results.csv`.
  4. **E4 (`app.py`, `tests/test_app.py`):** CAREOPS enterprise Streamlit UI (offline-only, KPI strip from real outputs, `@st.cache_resource` store, exact `st.text_input("Ask the care desk", key="question")`, `st.button("Ask", key="ask")`, `st.warning("Blocked: ...")`, `st.success(...)`, `st.error(...)`, `st.session_state.history`, sidebar history) + 5 `AppTest` checks -> `outputs/pytest_app.txt`.
  5. **E5 (`part_e_queue.py`):** Merge 293 accepted extractions with `created_at` and Part D `churn_scores.csv`; compute 25-ticket urgency-only and risk-aware queues with explicit rank maps (never alphabetical) -> `outputs/priority_queue.csv`, `outputs/queue_evaluation.json`.
- **Gate E:**
  - Extraction: `230 / 293 / 293` accepted (`1.0000 / 1.2333 / 1.2567` mean attempts); cleaning `30747 -> 28469` (`7.41%`); agreement `>= 0.99`.
  - Retrieval: 24 rows exact; chosen `article, k=3, threshold=0.30`; `hit_at_1` `0.70 / 0.7333`; ablation `bare 16/4` vs `six_rules 0/0`.
  - Guards: `14/14` pass (`G13=allow`); Rate limiter denies only indices `10, 11, 59`.
  - App tests: 5/5 pass in `outputs/pytest_app.txt`.
  - Queue: base `0.1386`, urgency-only `0.12` (`<= 0.25`, 17 Low-band), risk-aware `0.6087` (`>= 0.45`, `4.39x >= 3x`), first row `T0003, S0995, urgent, technical, High` (~0.74).

### Phase 6 — README, Clean-Clone Audit & Final Submission Check
- **Deliverable:** `README.md` containing:
  1. Overview, business problem, architecture, stack, structure, synthetic-data disclaimer, install steps.
  2. Exact `How to run` sequence (Section 5 below).
  3. All 17 numbered answers (`A-1` to `E-4`) backed strictly by measured outputs.
  4. 10-row trade-off ledger (`A-2, B-1, C-2, C-4, D-2, D-3, D-4, E-1, E-2, E-4`) with columns `Alternatives compared | Measured numbers and file | Choice | What it costs`.
  5. Decision memo (`<= 250` words) naming threshold, model, `max_attempts`, retrieval config, and the 3 mandatory risks (synthetic data, deterministic stand-in LLM, lexical hash embeddings).
- **Clean-Clone Audit:**
  1. Clone into a fresh folder, create a fresh venv, run the full `How to run` sequence end-to-end.
  2. Verify all 51 files in `outputs/` and 3 files in `data/clean/` exist and match gates.
  3. Verify UTF-8 in `pytest_*.txt`, zero dollar currency signs, zero external links, zero binaries/screenshots/PDFs, `data/care.db` ignored, and `main` is the only branch.

---

## 5. Canonical End-to-End Run Order

```bash
pip install -r requirements.txt
python generate_data.py
python part_a_ingest.py
python part_a_clean.py
python schema_check.py
python build_db.py
python run_queries.py
python part_b_reconcile.py
python part_c_stats.py
pytest -q tests/test_charts.py > outputs/pytest_charts.txt
python part_d_model.py
python part_e_extract.py
python rag.py
python guards.py
python part_e_queue.py
pytest -q tests/test_app.py > outputs/pytest_app.txt
```

*(Note: On Windows PowerShell 5.1, capture pytest logs using UTF-8 encoding rather than default `>` redirection so `outputs/pytest_charts.txt` and `outputs/pytest_app.txt` remain UTF-8.)*
