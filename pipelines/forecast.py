"""Predict the next 90 days of units per store x product with the 180 trained XGBoost models.

Replaces ml/etl/etl_prediction.py. Changes vs v1:
  * Reads from the dbt marts instead of the legacy daily_sales table.
  * FIX: v1 built day_of_week with BigQuery DAYOFWEEK (1 = Sunday) while the models were
    trained with pandas dayofweek (0 = Monday), so every prediction was shifted one day
    and Thursday/Friday were flagged as weekend. Features are now built exactly like training.
  * Stores forecast_origin_date so forecasts can be compared with actuals later.
  * Older runs are flagged is_latest = false only AFTER the new run is loaded
    (v1 did it before, leaving no current forecast if the load failed).
"""
import argparse
from datetime import datetime, timedelta, timezone

import joblib
import numpy as np
import pandas as pd
from google.cloud import bigquery

from pipelines.config import GCP_PROJECT_ID, MODELS_DIR, RAW_DATASET, bq_client, mart, query_df

FEATURES = ["day_of_week", "month", "year", "is_holiday", "is_weekend"]  # order used in training
HORIZON_DAYS = 90

SCHEMA = [
    bigquery.SchemaField("sale_date", "DATE"),
    bigquery.SchemaField("product_name", "STRING"),
    bigquery.SchemaField("product_category", "STRING"),
    bigquery.SchemaField("store_name", "STRING"),
    bigquery.SchemaField("city", "STRING"),
    bigquery.SchemaField("unit_price", "FLOAT"),
    bigquery.SchemaField("is_holiday", "BOOLEAN"),
    bigquery.SchemaField("total_units_predicted", "INTEGER"),
    bigquery.SchemaField("total_revenue", "FLOAT"),
    bigquery.SchemaField("is_latest", "BOOLEAN"),
    bigquery.SchemaField("generated_at", "TIMESTAMP"),
    bigquery.SchemaField("forecast_origin_date", "DATE"),
]


def build_features(dates: pd.DataFrame) -> pd.DataFrame:
    """Identical to the training notebook (xgboost_modelos_por_tienda_producto_mejorado_guardado)."""
    out = dates.copy()
    out["sale_date"] = pd.to_datetime(out["sale_date"])
    out["day_of_week"] = out["sale_date"].dt.dayofweek
    out["month"] = out["sale_date"].dt.month
    out["year"] = out["sale_date"].dt.year
    out["is_weekend"] = out["day_of_week"].isin([5, 6])
    out["is_holiday"] = out["is_holiday"].astype(bool)
    return out


def main(horizon: int = HORIZON_DAYS) -> int:
    origin = query_df(f"select max(sale_date) as d from {mart('mart_daily_sales')}")["d"].iloc[0]
    dates = query_df(f"""
        select sale_date, is_holiday from {mart('dim_date')}
        where sale_date between date_add(date '{origin}', interval 1 day)
                            and date_add(date '{origin}', interval {horizon} day)
    """)
    if dates.empty:
        raise RuntimeError(f"dim_date has no days after {origin}: extend the calendar.")
    X_dates = build_features(dates)

    stores = query_df(f"select store_name, city from {mart('dim_store')}")
    products = query_df(f"select product_name, product_category, unit_price, exclusive_city from {mart('dim_product')}")
    combos = stores.merge(products, how="cross")
    combos = combos[combos["exclusive_city"].isna() | (combos["exclusive_city"] == combos["city"])]

    preds, missing = [], []
    for row in combos.itertuples(index=False):
        model_file = MODELS_DIR / f"modelo_{row.store_name}_{row.product_name}.pkl"
        if not model_file.exists():
            missing.append(model_file.name)
            continue
        model = joblib.load(model_file)
        units = np.ceil(model.predict(X_dates[FEATURES])).clip(min=0).astype(int)
        preds.append(pd.DataFrame({
            "sale_date": X_dates["sale_date"].dt.date,
            "product_name": row.product_name,
            "product_category": row.product_category,
            "store_name": row.store_name,
            "city": row.city,
            "unit_price": row.unit_price,
            "is_holiday": X_dates["is_holiday"],
            "total_units_predicted": units,
            "total_revenue": units * row.unit_price,
        }))

    if missing:
        print(f"WARNING: {len(missing)} models not found, e.g. {missing[:3]}")
    if not preds:
        raise RuntimeError(f"No predictions produced. Are the .pkl models in {MODELS_DIR}?")

    out = pd.concat(preds, ignore_index=True)
    run_ts = datetime.now(timezone.utc)
    out["is_latest"] = True
    out["generated_at"] = run_ts
    out["forecast_origin_date"] = origin

    bq_client().load_table_from_dataframe(
        out,
        f"{GCP_PROJECT_ID}.{RAW_DATASET}.prediction_sales",
        job_config=bigquery.LoadJobConfig(
            schema=SCHEMA,
            write_disposition="WRITE_APPEND",
            schema_update_options=[bigquery.SchemaUpdateOption.ALLOW_FIELD_ADDITION],
        ),
    ).result()
    # Keeps the v1 assistant (which filters is_latest = TRUE) working.
    bq_client().query(
        f"update `{GCP_PROJECT_ID}.{RAW_DATASET}.prediction_sales` set is_latest = false "
        f"where is_latest and generated_at < timestamp('{run_ts.isoformat()}')"
    ).result()
    print(f"Forecast from {origin}: {len(out):,} rows, {len(preds)} models, {horizon} days")
    return len(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--horizon", type=int, default=HORIZON_DAYS)
    main(parser.parse_args().horizon)
