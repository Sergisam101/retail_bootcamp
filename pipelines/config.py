"""Shared settings. Everything is configurable through environment variables (see .env.example)."""
import os
from functools import lru_cache
from pathlib import Path

from google.cloud import bigquery

REPO_ROOT = Path(__file__).resolve().parent.parent

GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID", "retail-project-455206")
BQ_LOCATION = os.getenv("BQ_LOCATION", "us-central1")
RAW_DATASET = os.getenv("BQ_RAW_DATASET", "retail_sales")
MARTS_DATASET = os.getenv("BQ_MARTS_DATASET", "retail_marts")
MODELS_DIR = Path(os.getenv("FORECAST_MODELS_DIR", REPO_ROOT / "ml" / "models"))

# Hard cap on bytes scanned per query: a bug can never turn into a bill.
MAX_BYTES_BILLED = int(os.getenv("BQ_MAX_BYTES_BILLED", 1_000_000_000))


def raw(table: str) -> str:
    return f"`{GCP_PROJECT_ID}.{RAW_DATASET}.{table}`"


def mart(table: str) -> str:
    return f"`{GCP_PROJECT_ID}.{MARTS_DATASET}.{table}`"


@lru_cache(maxsize=1)
def bq_client() -> bigquery.Client:
    """Uses GOOGLE_APPLICATION_CREDENTIALS if set, otherwise gcloud application-default login."""
    return bigquery.Client(
        project=GCP_PROJECT_ID,
        location=BQ_LOCATION,
        default_query_job_config=bigquery.QueryJobConfig(maximum_bytes_billed=MAX_BYTES_BILLED),
    )


def query_df(sql: str):
    return bq_client().query(sql).result().to_dataframe()
