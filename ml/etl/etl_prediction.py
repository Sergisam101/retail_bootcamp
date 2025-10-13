import os
from pathlib import Path
import argparse
import shutil
import joblib
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from google.cloud import bigquery
from google.cloud import storage
from sklearn.ensemble import GradientBoostingRegressor

HERE = Path(__file__).resolve().parent.parent

# Configuraciones iniciales
CRED_PATH = (HERE.parent / "credentials.json").resolve()

os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(CRED_PATH)

# Inicializar cliente BigQuery
client = bigquery.Client()

print("🔍 Obteniendo última fecha registrada en daily_sales...")
# Paso 0: Obtener la última fecha en daily_sales
query_last_date = """
    SELECT MAX(sale_date) as last_date
    FROM `retail-project-455206.retail_sales.daily_sales`
"""
last_date = client.query(query_last_date).to_dataframe().iloc[0]['last_date']

print(f"📅 Última fecha encontrada: {last_date}")

# Paso 1: Obtener las siguientes 90 fechas desde dim_date
print("📆 Obteniendo fechas futuras desde dim_date...")
query_fechas = f"""
    SELECT sale_date, EXTRACT(DAYOFWEEK FROM sale_date) AS day_of_week, 
           EXTRACT(MONTH FROM sale_date) AS month, EXTRACT(YEAR FROM sale_date) AS year,
           is_holiday, FORMAT_DATE('%A', sale_date) AS day_name
    FROM `retail-project-455206.retail_sales.dim_date`
    WHERE sale_date BETWEEN DATE_ADD(DATE('{last_date}'), INTERVAL 1 DAY)
                        AND DATE_ADD(DATE('{last_date}'), INTERVAL 90 DAY)
"""
df_fechas = client.query(query_fechas).to_dataframe()

print("📦 Cargando tablas de productos y tiendas...")
# Paso 2: Leer dim_product y dim_store
df_product = client.query("SELECT * FROM `retail-project-455206.retail_sales.dim_product`").to_dataframe()
df_store = client.query("SELECT * FROM `retail-project-455206.retail_sales.dim_store`").to_dataframe()
df_product['product_name'] = df_product['product_name'].str.lower()
df_store['store_name'] = df_store['store_name'].str.lower()
df_store['city'] = df_store['city'].str.lower()

# Paso 3: Cross join + reglas de exclusividad
print("🔗 Aplicando combinaciones y reglas de exclusividad...")
df_cross = df_fechas.assign(key=1).merge(df_product.assign(key=1), on='key').merge(df_store.assign(key=1), on='key').drop('key', axis=1)

# Normalizar el formato de ciudad para aplicar reglas correctamente
df_cross['city'] = df_cross['city'].str.title()

# Aplicar reglas de exclusividad
df_cross = df_cross[
    ~((df_cross['product_name'] == 'leche de soya') & (df_cross['city'] != 'la paz')) &
    ~((df_cross['product_name'] == 'jugo multifruta') & (df_cross['city'] != 'cochabamba')) &
    ~((df_cross['product_name'] == 'té helado') & (df_cross['city'] != 'santa cruz'))
]

# Paso 4: Variables adicionales
print("🧮 Añadiendo variables adicionales...")
X_pred = df_cross.copy()
X_pred['is_weekend'] = X_pred['day_of_week'].isin([5,6])
features = ['sale_date', 'day_of_week', 'month', 'year', 'is_holiday', 'is_weekend', 'store_name', 'product_name']
features_model = ['day_of_week', 'month', 'year', 'is_holiday', 'is_weekend']
X_pred = X_pred[features]

# Paso 5-8: Loop por store/product para predecir
print("🤖 Iniciando predicciones por tienda y producto...")
predicciones = []

MODEL_PATH = (HERE.parent / "ml" / "models").resolve()

for (store, product), grupo in X_pred.groupby(['store_name', 'product_name']):
    model_file = f"{str(MODEL_PATH)}/modelo_{store}_{product}.pkl"
    if os.path.exists(model_file):
        try:

            model = joblib.load(model_file)
            X = X_pred[(X_pred['store_name'] == store) & (X_pred['product_name'] == product)]
            y_pred = model.predict(X[features_model])
            X['total_units_predicted'] = np.ceil(y_pred).astype(int)
            predicciones.append(X)

        except Exception as e:
            print(f"❌ Error al predecir para {store} - {product}: {e}")
    else:
        print(f"⚠️ Modelo no encontrado: {model_file}")

if not predicciones:
    raise ValueError("❗ No se generaron predicciones. Verifique si existen modelos y los datos están bien formateados.")

# Paso 9: Consolidar y transformar
print("🔄 Consolidando y transformando resultados...")
df_final = pd.concat(predicciones, ignore_index=True)
df_final = df_final.merge(df_product[['product_name', 'unit_price', 'category']], on='product_name', how='left')
df_final = df_final.merge(df_store[['store_name', 'city']], on='store_name', how='left')
df_final['total_revenue'] = df_final['unit_price'] * df_final['total_units_predicted']
df_final['is_latest'] = True
df_final['generated_at'] = datetime.now()

output = df_final[[
    'sale_date', 'product_name', 'category', 'store_name', 'city', 'unit_price', 'is_holiday',
    'total_units_predicted', 'total_revenue', 'is_latest', 'generated_at'
]].rename(columns={"category": "product_category"})

# Convertir columnas de texto a minúsculas
for col in ['product_name', 'product_category', 'store_name', 'city']:
    output[col] = output[col].str.lower()

# Paso 10: Marcar predicciones anteriores como no actuales
print("🧹 Limpiando registros anteriores (is_latest=False)...")
client.query("""
    UPDATE `retail-project-455206.retail_sales.prediction_sales`
    SET is_latest = FALSE
    WHERE is_latest = TRUE
""").result()

# Paso 11: Subir nuevos datos
print("⬆️ Subiendo nuevas predicciones a BigQuery...")
job_config = bigquery.LoadJobConfig(
    write_disposition="WRITE_APPEND",
    schema=[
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
        bigquery.SchemaField("generated_at", "TIMESTAMP")
    ]
)
client.load_table_from_dataframe(
    output,
    "retail-project-455206.retail_sales.prediction_sales",
    job_config=job_config
).result()

print("✅ Proceso de predicción completado y datos guardados en BigQuery.")
