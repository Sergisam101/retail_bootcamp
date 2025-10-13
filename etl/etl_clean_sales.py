import os
import argparse
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, lower, trim
from google.cloud import bigquery

# Ruta al conector BigQuery
jar_path = "file:///D:/Github/retail_bootcamp/jars/spark-bigquery-with-dependencies_2.12-0.36.0.jar"

# Definir HADOOP_HOME y entorno Python
os.environ["HADOOP_HOME"] = "D:/hadoop"
os.environ["PYSPARK_PYTHON"] = "D:/Programas/miniconda3/envs/retail_sim/python.exe"
os.environ["PYSPARK_DRIVER_PYTHON"] = "D:/Programas/miniconda3/envs/retail_sim/python.exe"

# Crear sesión Spark
print("\U0001F680 Iniciando sesión Spark...")
spark = SparkSession.builder \
    .appName("ETL Clean Sales") \
    .config("spark.jars", jar_path) \
    .config("spark.local.dir", "D:/spark-temp") \
    .getOrCreate()

# Argumentos del script
parser = argparse.ArgumentParser()
parser.add_argument('--mode', type=str, choices=['last_day', 'specific_day', 'range', 'full'], default='last_day')
parser.add_argument('--date', type=str, help='Fecha específica en formato YYYY-MM-DD')
parser.add_argument('--start_date', type=str, help='Fecha de inicio para modo range')
parser.add_argument('--end_date', type=str, help='Fecha de fin para modo range')
args = parser.parse_args()

# Generar query
print(f"\U0001F9E0 Modo seleccionado: {args.mode}")
if args.mode == "last_day":
    query = """
        SELECT *
        FROM `retail-project-455206.retail_sales.historical_sales`
        WHERE sale_date = (SELECT MAX(sale_date) FROM `retail-project-455206.retail_sales.historical_sales`)
    """
elif args.mode == "specific_day":
    query = f"""
        SELECT *
        FROM `retail-project-455206.retail_sales.historical_sales`
        WHERE sale_date = DATE('{args.date}')
    """
elif args.mode == "range":
    query = f"""
        SELECT *
        FROM `retail-project-455206.retail_sales.historical_sales`
        WHERE sale_date BETWEEN DATE('{args.start_date}') AND DATE('{args.end_date}')
    """
else:
    query = "SELECT * FROM `retail-project-455206.retail_sales.historical_sales`"

# Carga de datos desde BigQuery
try:
    print("\U0001F4E5 Ejecutando consulta a BigQuery...")
    df = spark.read.format("bigquery") \
        .option("query", query) \
        .option("parentProject", "retail-project-455206") \
        .option("viewsEnabled", "true") \
        .option("materializationDataset", "retail_sales") \
        .load()
    print("✅ Datos cargados desde BigQuery.")
except Exception as e:
    print("❌ Error al leer desde BigQuery:", str(e))
    spark.stop()
    exit(1)

if df.rdd.isEmpty():
    print("⚠️ No hay datos para procesar. ETL finalizado sin cambios.")
    spark.stop()
    exit(0)

# Limpieza
print("\U0001F9F9 Iniciando limpieza de datos...")
df_clean = df.dropna(subset=["sale_date", "product_id", "store_id", "unit_price", "units_sold"])
df_clean = df_clean.withColumn("product_name", lower(trim(col("product_name")))) \
                   .withColumn("store_zone", lower(trim(col("store_zone")))) \
                   .withColumn("city", lower(trim(col("city")))) \
                   .withColumn("day_of_week", lower(trim(col("day_of_week")))) \
                   .withColumn("revenue", col("unit_price") * col("units_sold")) \
                   .withColumn("has_discount", col("discount_pct") > 0) \
                   .withColumn("precio_con_descuento", col("unit_price") * (1 - col("discount_pct"))) \
                   .withColumn("es_fin_de_semana", col("day_of_week").isin("saturday", "sunday"))

# Eliminar registros previos si corresponde
try:
    client = bigquery.Client()
    if args.mode == 'full':
        print("\U0001F9F9 Borrando toda la tabla clean_sales...")
        client.query("DELETE FROM `retail-project-455206.retail_sales.clean_sales` WHERE TRUE").result()
    else:
        fechas = df_clean.select("sale_date").distinct().rdd.map(lambda r: r["sale_date"]).collect()
        fechas_str = ", ".join([f"DATE('{str(f)}')" for f in fechas])
        if fechas:
            print(f"\U0001F5D1 Borrando fechas: {fechas_str}...")
            delete_query = f"""
                DELETE FROM `retail-project-455206.retail_sales.clean_sales`
                WHERE sale_date IN ({fechas_str})
            """
            client.query(delete_query).result()
        else:
            print("⚠️ No se encontraron fechas únicas para borrar.")
except Exception as e:
    print("❌ Error al borrar datos previos:", str(e))
    spark.stop()
    exit(1)

# Escritura final
try:
    print("\U0001F4C4 Escribiendo en BigQuery...")
    df_clean.write.format("bigquery") \
        .option("table", "retail-project-455206.retail_sales.clean_sales") \
        .option("writeMethod", "direct") \
        .option("writeDisposition", "WRITE_APPEND") \
        .option("partitionField", "sale_date") \
        .mode("append") \
        .save()
    print("✅ ETL finalizado exitosamente 🚀")
except Exception as e:
    print("❌ Error en la escritura:", str(e))
finally:
    spark.stop()

## python etl_clean_sales.py
## python etl_clean_sales.py --mode full
## python etl_clean_sales.py --mode specific_day --date 2025-03-28
## python etl_clean_sales.py --mode range --start_date 2025-03-25 --end_date 2025-03-29