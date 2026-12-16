# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Enrollment forecast with out-of-sample backtesting
# MAGIC
# MAGIC **Question:** how many students will each institution have next school year, by state and level?
# MAGIC
# MAGIC | | |
# MAGIC |---|---|
# MAGIC | Grain | institution × state × public/private × level, one value per school year |
# MAGIC | Target | total enrollment (`MATRICULA`) one year ahead |
# MAGIC | Validation | walk-forward backtest: to predict year *t* every model only sees data up to *t − 1* |
# MAGIC | Metric | **WAPE** = Σ\|forecast − actual\| / Σ actual. Weighted by size, so large institutions count more |
# MAGIC | Tracking | every model and its metrics are logged to MLflow |
# MAGIC
# MAGIC Models compared:
# MAGIC 1. **naive**: next year = this year. The baseline any model has to beat.
# MAGIC 2. **national_growth**: this year × the national growth of the last year.
# MAGIC 3. **gbm**: gradient boosting that predicts the growth ratio of each institution, weighted by its size.

# COMMAND ----------

# MAGIC %pip install -q scikit-learn==1.10.0 mlflow
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

import mlflow
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor

CATALOGO = "workspace"
ESQUEMA = "anuies"
LLAVE = ["ENTIDAD", "SOSTENIMIENTO", "NOMBRE_INSTITUCION", "NIVEL"]
ANIOS_BACKTEST = list(range(2018, 2026))  # target years evaluated out of sample
FEATURES = ["ly1", "g1", "g2", "ni_share", "e_share", "ni_g", "age", "SOSTENIMIENTO", "NIVEL", "ENTIDAD"]
# max_iter chosen on 2018-2021 only (30 was best) and confirmed on 2022-2025; early stopping off so
# the result does not depend on the row order of the training data
GBM_PARAMS = dict(max_iter=30, learning_rate=0.05, early_stopping=False, random_state=0)

usuario = spark.sql("SELECT current_user()").first()[0]
mlflow.set_experiment(f"/Users/{usuario}/anuies_pronostico_matricula")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Panel: one row per series, one column per year

# COMMAND ----------

serie = (
    spark.table(f"{CATALOGO}.{ESQUEMA}.silver_matricula")
    .groupBy(*LLAVE, "ANIO_INICIO")
    .sum("MATRICULA", "NUEVO_INGRESO", "EGRESADOS")
    .toDF(*LLAVE, "ANIO", "MATRICULA", "NUEVO_INGRESO", "EGRESADOS")
    .toPandas()
)
serie["SID"] = serie.groupby(LLAVE).ngroup()
meta = serie.drop_duplicates("SID").set_index("SID")[LLAVE]

panel = serie.set_index(["SID", "ANIO"])[["MATRICULA", "NUEVO_INGRESO", "EGRESADOS"]].unstack("ANIO").fillna(0)
Y, NI, EG = panel["MATRICULA"], panel["NUEVO_INGRESO"], panel["EGRESADOS"]
ANIOS = list(Y.columns)
print(f"{len(Y):,} series, years {ANIOS[0]}-{ANIOS[-1]}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Features: everything is known at the end of year *t − 1*

# COMMAND ----------

def features(t: int) -> pd.DataFrame:
    """Rows to predict year t, built only from data up to t - 1."""
    f = pd.DataFrame(index=Y.index)
    y1, y2, y3 = Y[t - 1], Y.get(t - 2, 0), Y.get(t - 3, 0)
    f["ly1"] = np.log1p(y1)                                  # size
    f["g1"] = np.log1p(y1) - np.log1p(y2)                    # last year's growth
    f["g2"] = np.log1p(y2) - np.log1p(y3)                    # growth the year before
    f["ni_share"] = NI[t - 1] / y1.replace(0, np.nan)        # new entrants / enrollment: future inflow
    f["e_share"] = EG[t - 1] / y1.replace(0, np.nan)         # graduates / enrollment: future outflow
    f["ni_g"] = np.log1p(NI[t - 1]) - np.log1p(NI.get(t - 2, 0))
    f["age"] = (Y.loc[:, : t - 1] > 0).sum(axis=1)           # years with students
    for c in ["SOSTENIMIENTO", "NIVEL", "ENTIDAD"]:
        f[c] = meta[c].astype("category")
    f["y1"] = y1
    f["y"] = Y[t] if t in Y.columns else np.nan
    f["t"] = t
    return f[f["y1"] > 0]  # series without students last year can't be forecast from their history


historia = pd.concat([features(t) for t in ANIOS[3:]])
historia["ratio"] = (historia["y"] / historia["y1"]).clip(0, 3)  # growth ratio, capped against outliers


def entrenar_gbm(train: pd.DataFrame) -> HistGradientBoostingRegressor:
    modelo = HistGradientBoostingRegressor(categorical_features="from_dtype", **GBM_PARAMS)
    # Weighted by size: the metric is weighted by size, so the training loss should be too
    return modelo.fit(train[FEATURES], train["ratio"], sample_weight=train["y1"])

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Walk-forward backtest

# COMMAND ----------

def wape(pred, real):
    return float(np.abs(pred - real).sum() / real.sum())


resultados = []
for t in ANIOS_BACKTEST:
    train, test = historia[historia["t"] < t], historia[historia["t"] == t]
    crecimiento_nacional = Y[t - 1].sum() / Y[t - 2].sum()
    pronosticos = {
        "naive": test["y1"],
        "national_growth": test["y1"] * crecimiento_nacional,
        "gbm": test["y1"] * entrenar_gbm(train).predict(test[FEATURES]),
    }
    for modelo, pred in pronosticos.items():
        resultados.append({
            "anio": t,
            "modelo": modelo,
            "wape": wape(pred, test["y"]),
            "sesgo_total": float(pred.sum() / test["y"].sum() - 1),  # error of the national total
        })

backtest = pd.DataFrame(resultados)
display(backtest.pivot(index="anio", columns="modelo", values="wape").round(4))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Log each model to MLflow

# COMMAND ----------

for modelo, r in backtest.groupby("modelo"):
    with mlflow.start_run(run_name=modelo):
        mlflow.log_param("modelo", modelo)
        mlflow.log_param("anios_backtest", f"{ANIOS_BACKTEST[0]}-{ANIOS_BACKTEST[-1]}")
        if modelo == "gbm":
            mlflow.log_params(GBM_PARAMS)
            mlflow.log_param("features", ",".join(FEATURES))
        mlflow.log_metric("wape_promedio", r["wape"].mean())
        mlflow.log_metric("sesgo_total_promedio", r["sesgo_total"].mean())
        mlflow.log_metric("anios_mejor_que_naive", int(
            (r.set_index("anio")["wape"] < backtest[backtest.modelo == "naive"].set_index("anio")["wape"]).sum()
        ))
        for _, fila in r.iterrows():
            mlflow.log_metric("wape", fila["wape"], step=int(fila["anio"]))

resumen = backtest.groupby("modelo")[["wape", "sesgo_total"]].mean().round(4)
display(resumen)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Forecast for the next school year with the final model
# MAGIC
# MAGIC Trained on every year available, then applied to the last observed year.

# COMMAND ----------

ultimo = ANIOS[-1]
proximo = ultimo + 1
modelo_final = entrenar_gbm(historia)

nuevo = features(proximo)
nuevo["MATRICULA_PRONOSTICO"] = nuevo["y1"] * modelo_final.predict(nuevo[FEATURES])

with mlflow.start_run(run_name=f"gbm_final_{proximo}"):
    mlflow.log_params(GBM_PARAMS)
    mlflow.log_param("entrenado_hasta", ultimo)
    mlflow.log_param("sklearn_version", sklearn.__version__)  # results depend on the library version
    mlflow.sklearn.log_model(modelo_final, name="modelo")

pronostico = (
    nuevo.reset_index()[["SID", "y1", "MATRICULA_PRONOSTICO"]]
    .merge(meta.reset_index(), on="SID")
    .rename(columns={"y1": "MATRICULA_ULTIMO_ANIO"})
    .assign(
        CICLO_PRONOSTICO=f"{proximo}-{proximo + 1}",
        MATRICULA_ULTIMO_ANIO=lambda d: d["MATRICULA_ULTIMO_ANIO"].astype(int),
        MATRICULA_PRONOSTICO=lambda d: d["MATRICULA_PRONOSTICO"].round(0).astype(int),
    )[["CICLO_PRONOSTICO", *LLAVE, "MATRICULA_ULTIMO_ANIO", "MATRICULA_PRONOSTICO"]]
)

spark.createDataFrame(pronostico).write.mode("overwrite").option("overwriteSchema", True).saveAsTable(
    f"{CATALOGO}.{ESQUEMA}.gold_pronostico_matricula"
)

total_ultimo, total_pron = pronostico["MATRICULA_ULTIMO_ANIO"].sum(), pronostico["MATRICULA_PRONOSTICO"].sum()
print(f"National total {ultimo}: {total_ultimo:,} -> forecast {proximo}: {total_pron:,} ({total_pron / total_ultimo - 1:+.2%})")
