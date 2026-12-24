"""BigQuery access for the agent: dry-run (validation + cost) and capped execution."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

import pandas as pd
from google.cloud import bigquery
from google.oauth2 import service_account

from agent import config


class QueryError(RuntimeError):
    pass


@dataclass
class QueryResult:
    df: pd.DataFrame
    bytes_processed: int


class Warehouse:
    def __init__(self, client: bigquery.Client | None = None):
        self.client = client or self._make_client()
        self.project = config.GCP_PROJECT_ID
        self.dataset = config.MARTS_DATASET

    @staticmethod
    def _make_client() -> bigquery.Client:
        if os.path.exists(config.ASSISTANT_KEYFILE):
            creds = service_account.Credentials.from_service_account_file(config.ASSISTANT_KEYFILE)
            return bigquery.Client(project=config.GCP_PROJECT_ID, credentials=creds, location=config.BQ_LOCATION)
        return bigquery.Client(project=config.GCP_PROJECT_ID, location=config.BQ_LOCATION)

    def dry_run(self, sql: str) -> int:
        """Validates the SQL against the real schema without running it. Returns bytes to scan."""
        try:
            job = self.client.query(sql, job_config=bigquery.QueryJobConfig(dry_run=True, use_query_cache=False))
        except Exception as e:  # BadRequest, NotFound, Forbidden...
            raise QueryError(_clean(e)) from e
        if job.total_bytes_processed > config.MAX_BYTES_PER_QUERY:
            raise QueryError(
                f"La consulta leería {job.total_bytes_processed / 1e6:.0f} MB (máximo "
                f"{config.MAX_BYTES_PER_QUERY / 1e6:.0f} MB). Filtra por fecha o usa una tabla agregada."
            )
        return job.total_bytes_processed

    def run(self, sql: str) -> QueryResult:
        cfg = bigquery.QueryJobConfig(maximum_bytes_billed=config.MAX_BYTES_PER_QUERY)
        try:
            job = self.client.query(sql, job_config=cfg)
            df = job.result(timeout=60).to_dataframe()
        except Exception as e:
            raise QueryError(_clean(e)) from e
        return QueryResult(df=df, bytes_processed=job.total_bytes_processed or 0)

    def data_range(self) -> tuple[str, str]:
        df = self.run(
            f"SELECT MIN(sale_date) AS first_day, MAX(sale_date) AS last_day "
            f"FROM `{self.project}.{self.dataset}.mart_daily_sales`"
        ).df
        return str(df.first_day[0]), str(df.last_day[0])

    def catalog_values(self) -> dict[str, list[str]]:
        p, d = self.project, self.dataset
        stores = self.run(f"SELECT store_key, city_key FROM `{p}.{d}.dim_store` ORDER BY city_key, store_key").df
        products = self.run(
            f"SELECT product_key, product_category, exclusive_city FROM `{p}.{d}.dim_product` ORDER BY 2, 1"
        ).df
        return {
            "cities": sorted(stores.city_key.unique()),
            "stores": [f"{r.store_key} ({r.city_key})" for r in stores.itertuples()],
            "categories": sorted(products.product_category.unique()),
            "products": [
                r.product_key + (f" (solo {r.exclusive_city})" if r.exclusive_city else "")
                for r in products.itertuples()
            ],
        }


def _clean(e: Exception) -> str:
    msg = getattr(e, "message", None) or str(e)
    return msg.split("\n\nLocation:")[0].split(" reason:")[0][:500]


@lru_cache(maxsize=1)
def get_warehouse() -> Warehouse:
    return Warehouse()
