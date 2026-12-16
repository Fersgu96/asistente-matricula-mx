"""Loads the ANUIES CSV files into Snowflake as they are: ANUIES.RAW.MATRICULA_ANUIES.

Every column is loaded as text, plus the source file and the load time. Types, trimming and
de-duplication happen later, in dbt (staging layer), where they are versioned and tested.

Authentication uses a key pair, not a password (see .env.example).

Usage:
    python -m src.ingesta.carga_snowflake
"""

import glob
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import snowflake.connector
from dotenv import load_dotenv
from snowflake.connector.pandas_tools import write_pandas

TABLA = "MATRICULA_ANUIES"


def conectar() -> snowflake.connector.SnowflakeConnection:
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        authenticator="SNOWFLAKE_JWT",
        private_key_file=os.environ["SNOWFLAKE_PRIVATE_KEY_PATH"],
        role="ANUIES_DEV",
        warehouse="ANUIES_WH",
        database="ANUIES",
        schema="RAW",
    )


def main() -> None:
    load_dotenv(".env")
    archivos = sorted(glob.glob("data/raw/anuies/anuies_*.csv"))
    if len(archivos) != 26:
        raise SystemExit(f"Expected 26 CSV files, found {len(archivos)}: run the download first")

    fecha_carga = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    datos = pd.concat(
        pd.read_csv(f, dtype=str, keep_default_na=False).assign(
            ARCHIVO_ORIGEN=Path(f).name, FECHA_CARGA=fecha_carga
        )
        for f in archivos
    )

    with conectar() as conexion:
        ok, _, filas, _ = write_pandas(
            conexion, datos, TABLA, auto_create_table=True, overwrite=True, quote_identifiers=False
        )
        if not ok:
            raise SystemExit("The load into Snowflake failed")
        en_tabla = conexion.cursor().execute(f"SELECT COUNT(*) FROM {TABLA}").fetchone()[0]

    if en_tabla != len(datos):
        raise SystemExit(f"Rows in Snowflake ({en_tabla:,}) don't match the files ({len(datos):,})")
    print(f"Loaded {en_tabla:,} rows from {len(archivos)} files into ANUIES.RAW.{TABLA}")


if __name__ == "__main__":
    main()
