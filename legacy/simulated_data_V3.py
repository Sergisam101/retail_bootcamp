# ------------------------------
# Script: Generador Incremental GCP
# ------------------------------
import pandas as pd
import random
from datetime import datetime, timedelta
from google.cloud import bigquery
from google.oauth2 import service_account
from pathlib import Path
import os

# --- Configuración de GCP ---
# ruta absoluta del directorio donde está este script
HERE = Path(__file__).resolve().parent

# si credentials.json está en la carpeta padre:
CRED_PATH = (HERE.parent / "credentials.json").resolve()

credentials = service_account.Credentials.from_service_account_file(str(CRED_PATH))
project_id = "retail-project-455206"
dataset_id = "retail_sales"
bq_client = bigquery.Client(credentials=credentials, project=project_id)

# --- Cargar data histórica local ---
HIST_PATH = (HERE.parent / "data_synthetic" / "data" / "historical_sales.csv").resolve()
df_hist_all = pd.read_csv(str(HIST_PATH))

# --- Obtener última fecha registrada en BigQuery ---
query = f"SELECT MAX(sale_date) AS last_date FROM `{project_id}.{dataset_id}.historical_sales`"
last_date_bq = bq_client.query(query).result().to_dataframe().iloc[0, 0]
if pd.isna(last_date_bq):
    raise Exception("La tabla historical_sales está vacía en BigQuery.")

next_date = pd.to_datetime(last_date_bq) + timedelta(days=1)
next_date_str = next_date.strftime("%Y-%m-%d")

#end_date = pd.to_datetime("2025-10-11 00:00:00")
#end_date_str = end_date.strftime("%Y-%m-%d")

#print(f"Última fecha en BigQuery: {last_date_bq}, generando datos desde: {next_date_str} hasta: {end_date_str}")
print(f"Última fecha en BigQuery: {last_date_bq}, generando datos para: {next_date_str}")

# --- Filtrar datos para ese día ---
#df_day = df_hist_all[(df_hist_all["sale_date"] >= next_date_str) & (df_hist_all["sale_date"] <= end_date_str)]
df_day = df_hist_all[df_hist_all["sale_date"] == next_date_str]

if df_day.empty:
    raise Exception("No hay datos disponibles en historical_sales.csv para la siguiente fecha.")

# --- Subir a BigQuery ---
job_config = bigquery.LoadJobConfig(
    source_format=bigquery.SourceFormat.CSV,
    skip_leading_rows=1,
    autodetect=True,
    write_disposition="WRITE_APPEND"
)

# Guardar archivo temporal
temp_file = "temp_upload_day.csv"
df_day.to_csv(temp_file, index=False)

with open(temp_file, "rb") as source_file:
    load_job = bq_client.load_table_from_file(
        source_file,
        f"{dataset_id}.historical_sales",
        job_config=job_config
    )
    load_job.result()

print(f"Datos del {next_date_str} subidos correctamente a BigQuery.")
