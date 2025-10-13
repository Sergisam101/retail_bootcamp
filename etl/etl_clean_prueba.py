import os
from pathlib import Path
import sys
import argparse
import shutil
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, lower, trim, date_format, sum, dayofmonth, weekofyear, month, year
from google.cloud import bigquery

HERE = Path(__file__).resolve().parent

# Ruta al conector BigQuery
JAR_PATH = (HERE.parent / "jars" / "spark-bigquery-with-dependencies_2.12-0.36.0.jar").resolve()

python_path = Path(sys.executable).resolve()

# Definir HADOOP_HOME y entorno Python
os.environ["HADOOP_HOME"] = "D:/hadoop"
os.environ["PYSPARK_PYTHON"] = str(python_path)
os.environ["PYSPARK_DRIVER_PYTHON"] = str(python_path)

# Autenticación con Google Cloud (usar archivo de credenciales JSON)

os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = "credentials.json"

# Crear sesión Spark
print("🚀 Iniciando sesión Spark...")
spark = SparkSession.builder \
    .appName("ETL Clean Sales") \
    .config("spark.jars", str(JAR_PATH)) \
    .config("spark.local.dir", "D:/spark-temp") \
    .getOrCreate()

# Argumentos del script
parser = argparse.ArgumentParser()
parser.add_argument('--mode', type=str, choices=['last_day', 'specific_day', 'range', 'full'], default='last_day')
parser.add_argument('--date', type=str, help='Fecha específica en formato YYYY-MM-DD')
parser.add_argument('--start_date', type=str, help='Fecha de inicio para modo range')
parser.add_argument('--end_date', type=str, help='Fecha de fin para modo range')
parser.add_argument('--generate_daily', action='store_true', default=False, help='Generar o no la tabla daily_sales')
args = parser.parse_args()

# Generar query
print(f"🧠 Modo seleccionado: {args.mode}")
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

print(query)

# Carga de datos desde BigQuery
try:
    print("📥 Ejecutando consulta a BigQuery...")
    df = spark.read.format("bigquery") \
        .option("query", query) \
        .option("parentProject", "retail-project-455206") \
        .option("viewsEnabled", "true") \
        .option("materializationDataset", "retail_sales") \
        .option("credentialsFile", "D:/Github/retail_bootcamp/credentials.json") \
        .load()

    # Cargar dimensiones
    dim_store = spark.read.format("bigquery").option("table", "retail-project-455206.retail_sales.dim_store").load()
    dim_product = spark.read.format("bigquery").option("table", "retail-project-455206.retail_sales.dim_product").load()
    dim_date = spark.read.format("bigquery").option("table", "retail-project-455206.retail_sales.dim_date").load()

    print("✅ Datos cargados desde BigQuery.")
    
except Exception as e:
    print("❌ Error al leer desde BigQuery:", str(e))
    spark.stop()
    exit(1)

if df.rdd.isEmpty():
    print("⚠️ No hay datos para procesar. ETL finalizado sin cambios.")
    spark.stop()
    exit(0)

# Uniones
df_joined = df.drop("sale_date") \
    .join(dim_store, on="store_id", how="left") \
    .join(dim_product, on="product_id", how="left") \
    .join(dim_date, on="date_id", how="left")

# Transformaciones
print("🧹 Aplicando transformaciones...")
df_clean = df_joined.select(
    col("sale_date"),
    col("sale_id"),
    lower(trim(col("product_name"))).alias("product_name"),
    lower(trim(col("category"))).alias("product_category"),
    lower(trim(col("store_name"))).alias("store_name"),
    lower(trim(col("city"))).alias("city"),
    col("unit_price"),
    col("units_sold"),
    col("discount_pct"),
    (col("unit_price") * col("units_sold") * (1 - col("discount_pct"))).alias("revenue"),
    col("is_holiday"),
    (col("discount_pct") > 0).alias("has_discount"),
    date_format(col("sale_date"), "EEEE").alias("day_of_week"),
    date_format(col("sale_date"), "EEEE").isin("Saturday", "Sunday").alias("is_weekend")
)

# Columnas que no se agregan (clave de agrupación)
group_cols = [
    "sale_date", "sale_id", "product_name", "product_category",
    "store_name", "city", "unit_price", "discount_pct",
    "is_holiday", "has_discount", "day_of_week", "is_weekend"
]

# Agrupamos y sumamos las variables numéricas que pueden repetirse por producto
df_clean_grouped = df_clean.groupBy(group_cols).agg(
    sum("units_sold").alias("units_sold"),
    sum("revenue").alias("revenue")
)

print(df_clean.show(10, False, True))

# Eliminar temporal
shutil.rmtree("D:/spark-temp", ignore_errors=True)

spark.stop()