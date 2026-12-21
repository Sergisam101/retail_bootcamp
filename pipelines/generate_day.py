"""Simulate the next day(s) of Mayora sales and append them to the raw table.

Replaces legacy/simulated_data_V3.py, which needed a local historical_sales.csv.
Dimensions are read from BigQuery, so product/store ids always match.
Randomness is seeded with the date: re-running a day produces the same data.

    python -m pipelines.generate_day            # next missing day
    python -m pipelines.generate_day --days 7   # catch up a week
"""
import argparse
import random
from datetime import date, timedelta

import pandas as pd
from google.cloud import bigquery

from pipelines.config import RAW_DATASET, GCP_PROJECT_ID, bq_client, query_df, raw

EXCLUSIVE_PRODUCTS = {"la paz": "leche de soya", "cochabamba": "jugo multifruta", "santa cruz": "té helado"}
COLD_DRINKS = {"agua embotellada", "té helado", "refresco de cola"}
REGIONAL_BOOST = {
    "santa cruz": {"agua embotellada", "té helado", "refresco de cola", "energizante"},
    "la paz": {"leche de soya", "cereal en caja", "pan de molde"},
    "cochabamba": {"jugo multifruta"},
}

SCHEMA = [
    bigquery.SchemaField("sale_id", "STRING"),
    bigquery.SchemaField("date_id", "INTEGER"),
    bigquery.SchemaField("sale_date", "DATE"),
    bigquery.SchemaField("store_id", "STRING"),
    bigquery.SchemaField("product_id", "STRING"),
    bigquery.SchemaField("units_sold", "INTEGER"),
    bigquery.SchemaField("discount_pct", "FLOAT"),
]


def season(city: str, day: date) -> str:
    m = day.month
    if city == "la paz":
        if 5 <= m <= 8:
            return "invierno"
        if m == 12 or m <= 2:
            return "lluvia"
    elif city == "santa cruz":
        if m >= 11 or m <= 3:
            return "verano"
        if 6 <= m <= 8:
            return "invierno"
    return "templado"


def units_for(rng: random.Random, product: str, city: str, day: date, is_holiday: bool, is_pre_holiday: bool) -> int:
    """Same demand rules as the original historical generator (simulated_data_v2.ipynb)."""
    factor = 1.0
    if product in REGIONAL_BOOST.get(city, set()):
        factor *= 1.2
    s = season(city, day)
    if product in COLD_DRINKS:
        factor *= 0.8 if s == "invierno" else 1.2 if s == "verano" else 1.0
    if is_pre_holiday:
        factor *= 1.3
    if is_holiday:
        factor *= 0.7
    months_since_start = (day.year - 2020) * 12 + (day.month - 3)
    factor *= 1 + months_since_start * 0.02
    factor *= rng.uniform(0.9, 1.1)
    return int(rng.randint(10, 80) * factor)


def generate(day: date, stores: pd.DataFrame, products: pd.DataFrame, holidays: set) -> pd.DataFrame:
    rng = random.Random(int(day.strftime("%Y%m%d")))
    is_holiday = day in holidays
    is_pre_holiday = (day + timedelta(days=1)) in holidays
    common = [p for p in products["product_name"] if p not in EXCLUSIVE_PRODUCTS.values()]
    pid = dict(zip(products["product_name"], products["product_id"]))

    rows = []
    for city in stores["city"].unique():
        catalog = common + [EXCLUSIVE_PRODUCTS[city]]
        # Promotions are decided per city and product for the whole day
        promos = {p: (round(rng.uniform(0.10, 0.25), 2) if rng.random() < 0.1 else 0.0) for p in catalog}
        for store_id in stores.loc[stores["city"] == city, "store_id"]:
            for n in range(1, rng.randint(15, 25) + 1):
                sale_id = f"S{day:%Y%m%d}-{store_id}-{n:03d}"
                for product in rng.choices(catalog, k=rng.randint(1, 7)):
                    rows.append({
                        "sale_id": sale_id,
                        "date_id": int(day.strftime("%Y%m%d")),
                        "sale_date": day,
                        "store_id": store_id,
                        "product_id": pid[product],
                        "units_sold": units_for(rng, product, city, day, is_holiday, is_pre_holiday),
                        "discount_pct": promos[product],
                    })
    return pd.DataFrame(rows)


def main(days: int = 1) -> list[str]:
    stores = query_df(f"select store_id, lower(trim(city)) as city from {raw('dim_store')}")
    products = query_df(f"select product_id, lower(trim(product_name)) as product_name from {raw('dim_product')}")
    holidays = set(query_df(f"select cast(sale_date as date) as d from {raw('dim_date')} where is_holiday")["d"])
    last = query_df(f"select max(cast(sale_date as date)) as d from {raw('historical_sales')}")["d"].iloc[0]
    if pd.isna(last):
        raise RuntimeError("historical_sales is empty: load the history first (data_synthetic/simulated_data_v2.ipynb).")

    missing = [e for e in EXCLUSIVE_PRODUCTS.values() if e not in set(products["product_name"])]
    if missing:
        raise RuntimeError(f"dim_product is missing exclusive products: {missing}")

    new_days = [last + timedelta(days=i) for i in range(1, days + 1)]
    df = pd.concat([generate(d, stores, products, holidays) for d in new_days], ignore_index=True)

    job = bq_client().load_table_from_dataframe(
        df,
        f"{GCP_PROJECT_ID}.{RAW_DATASET}.historical_sales",
        job_config=bigquery.LoadJobConfig(schema=SCHEMA, write_disposition="WRITE_APPEND"),
    )
    job.result()  # a load job is atomic: either the whole day lands or nothing does
    loaded = [d.isoformat() for d in new_days]
    print(f"Loaded {len(df):,} rows for {loaded[0]} .. {loaded[-1]}")
    return loaded


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=1)
    main(parser.parse_args().days)
