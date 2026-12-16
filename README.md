# Airtel Care and Retention Desk

**Build and Evaluate a Churn Model and a Grounded Care Assistant**

> **Status: Planning & Scaffolding Stage**
> This `README.md` outlines the planned architecture, phased build roadmap, and verification gates for the capstone project. Pipeline modules, synthetic datasets, model results, and final evaluation answers will replace this roadmap once the starter files are added and all phases are executed and verified.
>
> **Synthetic Data Notice:** All data in this project is synthetic and used solely for academic analytics engineering simulation.

---

## 1. Business Objective

This project builds an end-to-end, offline-reproducible customer experience and retention system answering four operational questions:

1. **Data Trust & Ingestion:** Can raw subscriber, usage, and ticket data be reliably ingested, schema-validated, and deterministically cleaned?
2. **Service-Level Evidence:** Is customer care meeting its service-level targets, and what do statistical tests and sampling experiments reveal?
3. **Churn Prediction & Retention Economics:** Which subscribers are at risk of leaving, and which outreach probability threshold maximizes net retention value in INR?
4. **Grounded Care Assistant & Triage:** Can an offline assistant answer policy questions strictly from approved help-centre articles, block prompt injections and rate-limit abuse, and prioritize support queues using churn risk?

---

## 2. Current Repository Contents

- `BUILD_PLAN.md` — Detailed phase-by-phase build roadmap, gates, and non-negotiable engineering rules.
- `docs/MODULE_SPECS.md` — Module signatures, SQL query specifications, trap checklist, and complete 51-file output inventory.
- `.gitignore` — Excludes `.env`, `data/care.db`, `__pycache__/`, `*.py[cod]`, `.pytest_cache/`, `.venv/`, and `venv/`.
- `pytest.ini` — Configures `pythonpath = .` for test discovery.
- `LICENSE` — Repository license.

---

## 3. Planned Phased Build Roadmap

| Phase | Scope | Marks | Planned Deliverables | Key Verification Targets |
| :--- | :--- | :---: | :--- | :--- |
| **Phase 0** | Setup & Data Generation | — | `.venv`, pinned `requirements.txt`, 4 verbatim starter files | `generate_data.py` prints `2450 3582 8 30 16 40 14` and writes 8 files in `data/` |
| **Phase 1 (Part A)** | Ingestion, Audit, Validation & Cleaning | **18** | `part_a_ingest.py`, `schema_check.py`, `part_a_clean.py`, `data/clean/*` | `3,594` raw -> `3,582` unique tickets; `2,388` clean subscribers (`331` churned); `0` clean violations; matching SHA-256 across two full runs; plan-median MAE `<= 80` INR |
| **Phase 2 (Part B)** | Relational SQLite Warehouse & SQL | **18** | `schema.sql`, `build_db.py`, `queries.sql`, `part_b_reconcile.py` | Table counts `8 / 2388 / 30 / 3568 / 14328`; 5 `IntegrityError` constraint checks + defaults check; `q01`–`q09` + 6/6 pandas & DuckDB reconciliations |
| **Phase 3 (Part C)** | Statistical Analysis & Tested Charts | **14** | `part_c_stats.py`, `charts.py`, `tests/test_charts.py` | `3,492` closed tickets; CLT simulation; hypothesis tests `T1`–`T5`; 95% metro CIs; Type I error & power simulations; passing `pytest` chart suite |
| **Phase 4 (Part D)** | Churn Modelling, Leakage & Cost Thresholding | **28** | `part_d_model.py` | `1,910 / 478` stratified split; 11-feature leakage scan; 16-model 5-fold CV; imbalance comparison (`SMOTE(random_state=42)`); economic sweep (`INR 500` contact cost, `INR 4,800` retained value); 2,388 out-of-fold scores |
| **Phase 5 (Part E)** | Extraction, RAG, Guards, CAREOPS UI & Queue | **22** | `contract.py`, `part_e_extract.py`, `rag.py`, `guards.py`, `app.py`, `tests/test_app.py`, `part_e_queue.py` | JSON extraction with retry feedback; 24-config retrieval grid + prompt ablation; 14/14 guard checks + `(t-60, t]` rate limiter; Streamlit `AppTest` suite; 25-ticket risk-aware priority queue |
| **Phase 6** | Final Documentation & Clean-Clone Audit | *(All)* | Final `README.md` (`A-1` to `E-4`, 10-row ledger, `<= 250`-word memo) | Fresh-clone end-to-end execution, UTF-8 test logs, zero prohibited binaries/links |

---

## 4. Planned End-to-End Execution Sequence

Once all phases are implemented, the entire project will be reproducible offline from a clean clone via:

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

*(On Windows PowerShell 5.1, pytest logs will be written with explicit UTF-8 encoding rather than default UTF-16 redirection.)*

---

## 5. Planned Technology Stack

- **Language:** Python 3.12+ (local interpreter: Python 3.14.7)
- **Data & SQL:** `pandas`, `numpy`, `sqlite3` (stdlib), `duckdb`
- **Statistics & Visualization:** `scipy`, `matplotlib`, `seaborn`
- **Machine Learning:** `scikit-learn`, `imbalanced-learn`
- **UI & Testing:** `streamlit`, `requests`, `pytest`

Exact dependency versions will be pinned in `requirements.txt` after `.venv` installation and verification.

---

## 6. Pending Prerequisites to Begin Phase 0

1. Add the four verbatim starter scripts (`generate_data.py`, `mock_api.py`, `mock_llm.py`, `run_queries.py`).
2. Provide the complete original project brief and FAQ PDF for final field-level schema and wording checks.
3. Install remaining Python dependencies (`scipy`, `scikit-learn`, `imbalanced-learn`, `duckdb`, `matplotlib`, `seaborn`, `pytest`) into `.venv`.

For full module contracts and all 51 planned output files, see `BUILD_PLAN.md` and `docs/MODULE_SPECS.md`.
