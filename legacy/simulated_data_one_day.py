import pandas as pd
import random
from datetime import datetime, timedelta
from google.cloud import bigquery
from google.oauth2 import service_account

# Configuración
credentials = service_account.Credentials.from_service_account_file("credentials.json")
project_id = "retail-project-455206"
dataset_id = "retail_sales"
bq_client = bigquery.Client(credentials=credentials, project=project_id)

# Cargar datos base
df_store = pd.read_csv("dim_store.csv")
df_product = pd.read_csv("dim_product.csv")
df_date = pd.read_csv("dim_date.csv")
df_hist = pd.read_csv("historical_sales.csv")

# Determinar próxima fecha
last_date = pd.to_datetime(df_hist["sale_date"].max())
next_date = last_date + timedelta(days=1)
next_date_str = next_date.strftime("%Y-%m-%d")
next_date_id = int(next_date.strftime("%Y%m%d"))
next_date

# Obtener info de fecha
is_feriado = df_date.loc[df_date["sale_date"] == pd.to_datetime(next_date), "is_holiday"].any()
is_pre_feriado = df_date.loc[df_date["sale_date"] == pd.to_datetime(next_date + timedelta(days=1)), "is_holiday"].any()

# Utilidades
productos_exclusivos = {
    "La Paz": "Leche de soya",
    "Cochabamba": "Jugo multifruta",
    "Santa Cruz": "Té helado"
}

feriados_nacionales = df_date[df_date["is_holiday"]]["sale_date"].astype(str).tolist()
feriados_departamentales = {
    "La Paz": ["2024-07-16", "2025-07-16"],
    "Cochabamba": ["2024-09-14", "2025-09-14"],
    "Santa Cruz": ["2024-09-24", "2025-09-24"]
}

def obtener_temporada(ciudad, fecha):
    mes = fecha.month
    if ciudad == "La Paz":
        if 5 <= mes <= 8:
            return "invierno"
        elif 12 <= mes or mes <= 2:
            return "lluvia"
    elif ciudad == "Santa Cruz":
        if 11 <= mes or mes <= 3:
            return "verano"
        elif 6 <= mes <= 8:
            return "invierno"
    return "templado"

def generar_unidades_vendidas(producto, ciudad, temporada, es_pre_feriado, es_dia_feriado, fecha):
    base = random.randint(10, 80)
    factor = 1.0
    if ciudad == "Santa Cruz" and producto in ["Agua embotellada", "Té helado", "Refresco de cola", "Energizante"]:
        factor *= 1.2
    elif ciudad == "La Paz" and producto in ["Leche de soya", "Cereal en caja", "Pan de molde"]:
        factor *= 1.2
    elif ciudad == "Cochabamba" and producto == "Jugo multifruta":
        factor *= 1.2
    if temporada == "invierno" and producto in ["Agua embotellada", "Té helado", "Refresco de cola"]:
        factor *= 0.8
    elif temporada == "verano" and producto in ["Agua embotellada", "Té helado", "Refresco de cola"]:
        factor *= 1.2
    if es_pre_feriado:
        factor *= 1.3
    if es_dia_feriado:
        factor *= 0.7
    months_since_start = (fecha.year - 2024) * 12 + (fecha.month - 3)
    monthly_growth = 1 + months_since_start * 0.03
    factor *= monthly_growth
    factor *= random.uniform(0.9, 1.1)
    return int(base * factor)

# Generar ventas para el nuevo día
data = []
sale_counter = df_hist.shape[0] + 1

# Preparar promociones únicas por producto y ciudad
promo_lookup = {}
for _, store in df_store.iterrows():
    ciudad = store["city"]
    productos = df_product["product_name"].tolist() + [productos_exclusivos[ciudad]]
    promo_lookup[ciudad] = {
        prod: (random.random() < 0.1, round(random.uniform(0.10, 0.25), 2)) for prod in productos
    }

for _, store in df_store.iterrows():
    ciudad = store["city"]
    productos = df_product["product_name"].tolist() + [productos_exclusivos[ciudad]]
    num_sales = random.randint(15, 25)
    for _ in range(num_sales):
        sale_id = f"S{next_date.strftime('%Y%m%d')}-{sale_counter:06d}"
        sale_counter += 1
        productos_vendidos = random.choices(productos, k=random.randint(1, 7))
        for prod in productos_vendidos:
            product_id = df_product[df_product["product_name"] == prod]["product_id"].values[0]
            temporada = obtener_temporada(ciudad, next_date)
            units = generar_unidades_vendidas(prod, ciudad, temporada, is_pre_feriado, is_feriado, next_date)
            is_promo, discount_pct = promo_lookup[ciudad][prod]
            if not is_promo:
                discount_pct = 0.0
            data.append({
                "sale_id": sale_id,
                "date_id": next_date_id,
                "sale_date": next_date.date(),
                "store_id": store["store_id"],
                "product_id": product_id,
                "units_sold": units,
                "discount_pct": discount_pct
            })

# Actualizar CSV y subir a BigQuery
df_new = pd.DataFrame(data)
df_new.to_csv("historical_sales.csv", mode="a", header=False, index=False)

# Subir solo los nuevos datos a BigQuery
job_config = bigquery.LoadJobConfig(
    source_format=bigquery.SourceFormat.CSV,
    skip_leading_rows=0,
    autodetect=True,
    write_disposition="WRITE_APPEND",
)
with open("historical_sales.csv", "rb") as f:
    f.seek(0, 2)
    size = f.tell()
    f.seek(size - df_new.to_csv(index=False).encode().__sizeof__())
    load_job = bq_client.load_table_from_dataframe(df_new, f"{dataset_id}.historical_sales", job_config=job_config)
    load_job.result()

print(f"Datos del {next_date.date()} agregados correctamente.")