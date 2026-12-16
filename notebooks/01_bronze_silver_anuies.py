# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · ANUIES: bronze and silver layers
# MAGIC
# MAGIC Reads the 26 yearbook CSVs uploaded to the Unity Catalog volume and builds two Delta tables:
# MAGIC
# MAGIC | Layer | Table | What it holds |
# MAGIC |---|---|---|
# MAGIC | Bronze | `workspace.anuies.bronze_matricula` | The CSVs as they come, plus the source file and load time |
# MAGIC | Silver | `workspace.anuies.silver_matricula` | Typed and cleaned: numeric measures, school year as a number, trimmed text |
# MAGIC
# MAGIC Grain: school year × state × public/private × institution × level × broad field × program.

# COMMAND ----------

CATALOGO = "workspace"
ESQUEMA = "anuies"
RUTA_CSV = f"/Volumes/{CATALOGO}/{ESQUEMA}/raw/*.csv"
FILAS_ESPERADAS = 770_217  # counted locally on the 26 downloaded files

# COMMAND ----------

# MAGIC %md
# MAGIC ## Bronze: load the files as they are

# COMMAND ----------

from pyspark.sql.functions import col, current_timestamp

bronze = (
    spark.read.option("header", True)
    .option("encoding", "UTF-8")
    .option("inferSchema", False)  # everything as text in bronze: types are fixed in silver
    .csv(RUTA_CSV)
    .withColumn("ARCHIVO_ORIGEN", col("_metadata.file_name"))
    .withColumn("FECHA_CARGA", current_timestamp())
)

bronze.write.mode("overwrite").option("overwriteSchema", True).saveAsTable(
    f"{CATALOGO}.{ESQUEMA}.bronze_matricula"
)

filas = spark.table(f"{CATALOGO}.{ESQUEMA}.bronze_matricula").count()
if filas != FILAS_ESPERADAS:
    raise ValueError(f"Bronze has {filas:,} rows, expected {FILAS_ESPERADAS:,}")
print(f"Bronze OK: {filas:,} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Silver: types and cleaning

# COMMAND ----------

from pyspark.sql.functions import substring, sum as spark_sum, trim, upper

DIMENSIONES = ["ENTIDAD", "SOSTENIMIENTO", "NOMBRE_INSTITUCION", "NIVEL", "CAMPO_AMPLIO", "CARRERA"]

silver = (
    spark.table(f"{CATALOGO}.{ESQUEMA}.bronze_matricula")
    # 2024-2025 -> 2024: the year the school year starts, usable as a time axis
    .withColumn("ANIO_INICIO", substring("CICLO", 1, 4).cast("int"))
    .withColumn("MATRICULA", col("MAT_TOTAL").cast("int"))
    .withColumn("NUEVO_INGRESO", col("NI").cast("int"))
    .withColumn("EGRESADOS", col("E").cast("int"))
)
for c in DIMENSIONES:
    silver = silver.withColumn(c, upper(trim(col(c))))

silver = silver.select("CICLO", "ANIO_INICIO", *DIMENSIONES, "MATRICULA", "NUEVO_INGRESO", "EGRESADOS")

# Quality checks: a failed check stops the notebook before writing
nulos = silver.filter(
    col("MATRICULA").isNull() | col("NUEVO_INGRESO").isNull() | col("EGRESADOS").isNull()
).count()
if nulos:
    raise ValueError(f"{nulos:,} rows have a measure that isn't a number")

# The source sometimes has the same program twice, differing only by a stray space
# (" LICENCIATURA EN TURISMO" vs "LICENCIATURA EN TURISMO"). After trimming they share a key,
# so they are summed into one row. The national totals must not change.
MEDIDAS = ["MATRICULA", "NUEVO_INGRESO", "EGRESADOS"]
totales_antes = silver.agg(*[spark_sum(m).alias(m) for m in MEDIDAS]).first()

silver = silver.groupBy("CICLO", "ANIO_INICIO", *DIMENSIONES).agg(
    *[spark_sum(m).cast("int").alias(m) for m in MEDIDAS]
)

totales_despues = silver.agg(*[spark_sum(m).alias(m) for m in MEDIDAS]).first()
if totales_antes != totales_despues:
    raise ValueError(f"Totals changed when merging keys: {totales_antes} -> {totales_despues}")

silver.write.mode("overwrite").option("overwriteSchema", True).saveAsTable(
    f"{CATALOGO}.{ESQUEMA}.silver_matricula"
)
print("Silver OK")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Check: national totals per school year

# COMMAND ----------

display(
    spark.sql(f"""
        SELECT CICLO,
               SUM(MATRICULA)     AS matricula,
               SUM(NUEVO_INGRESO) AS nuevo_ingreso,
               SUM(EGRESADOS)     AS egresados
        FROM {CATALOGO}.{ESQUEMA}.silver_matricula
        GROUP BY CICLO
        ORDER BY CICLO
    """)
)
