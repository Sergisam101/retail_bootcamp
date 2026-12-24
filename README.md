# Mayora Retail — Analytics Engineering + Forecasting + GenAI

End-to-end analytics project for **Mayora**, a simulated Bolivian wholesale chain
(10 stores, 3 cities, 20 products, 2020–2026 synthetic data):

`synthetic data → BigQuery → dbt (tested star schema) → XGBoost demand forecast → GenAI BI assistant`

> **v2 (branch `v2`, in progress).** v1 used PySpark + manual scripts. v2 rebuilds the platform
> to be reproducible, tested and nearly free to run. See [Roadmap](#roadmap).

---

## Architecture (v2)

```
Local Docker ─ Airflow 2.11 (LocalExecutor)
   └─ retail_daily_pipeline  (@daily, 1 run = 1 simulated business day)
        1. generate_and_load_day   pipelines/generate_day.py  → BigQuery raw.historical_sales
        2. dbt_core                dbt models + 40 data tests (Astronomer Cosmos, 1 task per model)
        3. forecast_90_days        pipelines/forecast.py      → 180 XGBoost models → raw.prediction_sales
        4. dbt_forecast            forecast vs. actual + latest forecast marts

BigQuery
   retail_sales    raw tables (sales lines, dims, predictions)
   retail_staging  dbt views   (cleaning, accent-free keys)
   retail_marts    dbt tables  (dim_*, fct_sales, mart_daily_sales, mart_forecast_*)
```

### dbt models

| Model | Grain | Notes |
|---|---|---|
| `fct_sales` | ticket × product | Incremental (insert_overwrite, last 3 days), partitioned by date |
| `mart_daily_sales` | date × store × product | Official table for dashboard and assistant: units, tickets, gross/net revenue, discounts |
| `mart_forecast_vs_actual` | date × store × product | Shortest-horizon forecast vs. actual, abs % error |
| `mart_forecast_latest` | date × store × product | Current 90-day forecast |
| `dim_store`, `dim_product`, `dim_date` | — | Accent-free keys (`te helado`, `urubo`) for reliable filtering |

Tests include uniqueness/not-null/relationships, value ranges, **no missing days**, and the
business rule that **city-exclusive products are never sold in other cities**.

### Cost controls
* Every BigQuery query is capped with `maximum_bytes_billed` (1 GB) — in dbt and in Python.
* Staging = views, facts = partitioned + clustered, incremental loads.
* Airflow runs locally in Docker (no Cloud Composer). Expected monthly cost: **~$0** (BigQuery free tier).

---

## Run it

### 1. Credentials
Create a service account with **BigQuery Data Editor** + **BigQuery Job User** and save its JSON key
as `credentials/airflow-sa.json` (the folder is git-ignored).

### 2. Airflow (Docker)
```bash
cd orchestration
cp .env.example .env        # edit project id / region / admin password
docker compose up -d --build
```
Open http://localhost:8080, enable `retail_daily_pipeline`, or trigger it with `{"days": 7}` to simulate a week.

### 3. dbt only (without Airflow)
```bash
pip install "dbt-bigquery~=1.12.5"
gcloud auth application-default login
cd dbt
export GCP_PROJECT_ID=retail-project-455206 DBT_PROFILES_DIR=.
dbt build          # models + tests
dbt docs generate && dbt docs serve
```

### 4. Ask the Data — GenAI assistant (v2)
```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # Python 3.10+
cp .env.example .env          # add GEMINI_API_KEY and/or GROQ_API_KEY (free tiers)
# read-only service account key (BigQuery Data Viewer + Job User) -> credentials/assistant-sa.json
streamlit run app/streamlit_app.py
pytest -q                     # 41 tests, no API calls
```

The v1 assistant (`genai_assistant/`) is kept unchanged as the evaluation baseline.

## Ask the Data — how the agent works

```
question ─► retrieve ─► plan (LLM) ──sql──► validate ──► execute ──► answer (LLM)
            metrics.yaml   │  ▲            sqlglot +      BigQuery     only numbers
            synonyms (es)  │  └── retry with the error ── dry-run ◄──┘ from the result
                           └─ chat / refuse (no data for margins, customers, stock…)
```

* **Semantic layer** ([semantic/metrics.yaml](semantic/metrics.yaml)): 15 official metrics (net revenue,
  tickets, average ticket, promo share, holiday lift, forecast, forecast wMAPE…), each with one SQL
  definition and Spanish synonyms, plus the concepts that **cannot** be answered (no cost, customer or
  inventory data) so the agent refuses instead of inventing.
* **Guardrails**: single read-only `SELECT`, only `retail_marts` tables, forced `LIMIT`, BigQuery dry-run
  with a 200 MB cap, and a read-only service account (writes are denied by IAM as a second barrier).
* **Self-correction**: BigQuery errors are fed back to the model (up to 3 attempts).
* **Relative dates** ("last month") are anchored to the last day with data, not the real calendar.
* **Models** via OpenAI-compatible APIs: Gemini (`gemini-3.5-flash-lite`) and open-source models on Groq
  (`qwen/qwen3.8-27b`, `openai/gpt-oss-120b`). Each answer logs latency, tokens (incl. reasoning) and bytes scanned.

---

## Fixes in v2
* **Forecast weekday bug:** v1 passed BigQuery `DAYOFWEEK` (1 = Sunday) to models trained with pandas
  `dayofweek` (0 = Monday): every forecast was shifted one day and Thu/Fri were treated as weekend.
* **Corrupted assistant prompt:** stray PySpark code was pasted inside the schema and the SQL examples.
* **Non-reproducible ingestion:** v1 needed a local CSV; v2 generates each day from BigQuery dimensions
  with a date-based seed (same day → same data).
* Forecast runs are only marked stale *after* the new run loads (v1 cleared them first).

## Roadmap
- [x] **Week 1** — repo cleanup, dbt replaces PySpark, Airflow in Docker, forecast fix
- [x] **Week 2** — semantic layer (`metrics.yaml`) + LangGraph agent with SQL validation; Gemini and open-source models via API
- [ ] **Week 3** — ~100-question evaluation set, v1 vs. v2 and model comparison, weekly eval DAG
- [ ] **Week 4** — deployed app, results write-up, demo video

## Repository layout
```
agent/            LangGraph text-to-SQL agent (semantic retrieval, SQL guard, BigQuery, LLM factory)
app/              Streamlit chat for the agent
semantic/         metrics.yaml — the semantic layer
tests/            pytest suite (guard, retrieval, graph routing with fakes)
pipelines/        ingestion + forecast (Python, run by Airflow)
dbt/              dbt project (models, tests, macros)
orchestration/    Dockerfile, docker-compose, DAGs
genai_assistant/  v1 assistant (baseline for the evaluation)
ml/models/        180 trained XGBoost models (.pkl) — store × product
ml/notebooks/     training notebooks (archive/ = older iterations)
data_synthetic/   notebooks that generated the 2020–2026 history
dashboards/       Power BI report
legacy/           v1 PySpark ETL and scripts, kept for reference
```

---

**Sergio Samuel Flores Llanque** — Data & BI Analyst · 🇧🇴 Bolivia
