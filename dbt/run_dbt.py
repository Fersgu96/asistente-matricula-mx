"""Runs dbt with the credentials from the project's .env file.

dbt reads connection settings from environment variables (see profiles.yml); this wrapper
loads .env first so they never need to be typed or stored anywhere else.

Usage (from the project root):
    python dbt/run_dbt.py deps
    python dbt/run_dbt.py build
"""

import sys
from pathlib import Path

from dbt.cli.main import dbtRunner
from dotenv import load_dotenv

CARPETA_DBT = Path(__file__).parent
load_dotenv(CARPETA_DBT.parent / ".env")

argumentos = sys.argv[1:] + ["--project-dir", str(CARPETA_DBT), "--profiles-dir", str(CARPETA_DBT)]
resultado = dbtRunner().invoke(argumentos)
sys.exit(0 if resultado.success else 1)
