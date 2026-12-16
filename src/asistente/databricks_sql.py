"""Runs a query on the Databricks SQL warehouse and returns the rows as dictionaries."""

import os

from databricks import sql


def ejecutar(consulta: str) -> list[dict]:
    with sql.connect(
        server_hostname=os.environ["DATABRICKS_HOST"],
        http_path=os.environ["DATABRICKS_HTTP_PATH"],
        access_token=os.environ["DATABRICKS_TOKEN"],
    ) as conexion, conexion.cursor() as cursor:
        cursor.execute(consulta)
        columnas = [c[0] for c in cursor.description]
        return [dict(zip(columnas, fila)) for fila in cursor.fetchall()]
