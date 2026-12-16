"""Download the ANUIES higher-education yearbook (public data) by school year.

The site https://anuario.anuies.mx/ has no file downloads: its page calls an internal
JSON endpoint (POST to the same URL, action=consulta). This script calls that endpoint
with the same fields the page sends, pages through the results and saves one CSV per
school year in data/raw/anuies/.

Grain: state x funding (public/private) x institution x level x broad field x program.
Measures: total enrollment (MAT_TOTAL), new entrants (NI) and graduates (E).

Usage:
    python -m src.ingesta.descarga_anuies                       # every school year
    python -m src.ingesta.descarga_anuies --ciclos 2024-2025    # one or more years
"""

import argparse
import csv
import time
from pathlib import Path

import requests

URL = "https://anuario.anuies.mx/"
CICLOS = [f"{a}-{a + 1}" for a in range(2025, 1999, -1)]
PAGE_SIZE = 3000
PAUSE_SECONDS = 1.0  # be polite with a public service
OUT_DIR = Path("data/raw/anuies")
DIMENSIONES = ["ENTIDAD", "SOSTENIMIENTO", "NOMBRE_INSTITUCION", "NIVEL", "CAMPO_AMPLIO", "CARRERA"]
MEDIDAS = ["MAT_TOTAL", "NI", "E"]


def payload(ciclo: str, page: int) -> list[tuple[str, str]]:
    campos = {
        "action": "consulta",
        "ciclo": ciclo,
        "desagSexo": "0",
        "desagDiscapacidad": "0",
        "desagEdad": "0",
        "desagHLI": "0",
        "desagProcedencia": "0",
        "includeEnts": "1",
        "entMode": "all",
        "includeMuns": "0",
        "munMode": "all",
        "includeSos": "1",
        "sosVals": '["PÚBLICO","PARTICULAR"]',
        "includeAnuies": "0",
        "includeSub": "0",
        "subMode": "all",
        "includeInstitucion": "1",
        "includeEscuela": "0",
        "includeNivel": "1",
        "includeModalidad": "0",
        "includePrograma": "1",
        "includeStem": "0",
        "includeCampoAmplio": "1",
        "includeCampoEspecifico": "0",
        "includeCampoDetallado": "0",
        "includeCampoUnitario": "0",
        "pageSize": str(PAGE_SIZE),
        "page": str(page),
        "maxRows": str(PAGE_SIZE),
    }
    pares = list(campos.items())
    pares += [("vars[]", v) for v in ("MATRÍCULA", "NUEVO INGRESO (NI)", "EGRESADOS")]
    pares.append(("niProcedencia[]", ""))
    return pares


def descargar_ciclo(sesion: requests.Session, ciclo: str) -> Path:
    destino = OUT_DIR / f"anuies_{ciclo}.csv"
    filas_total = 0
    with destino.open("w", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=["CICLO"] + DIMENSIONES + MEDIDAS)
        escritor.writeheader()
        page = 1
        while True:
            r = sesion.post(URL, data=payload(ciclo, page), timeout=120)
            r.raise_for_status()
            j = r.json()
            if not j.get("ok"):
                raise RuntimeError(f"{ciclo} page {page}: {j.get('error')}")
            if j.get("dims") != DIMENSIONES:
                raise RuntimeError(f"{ciclo}: unexpected dimensions {j.get('dims')}")
            filas = j.get("rows") or []
            for fila in filas:
                escritor.writerow({"CICLO": ciclo, **{k: fila.get(k) for k in DIMENSIONES + MEDIDAS}})
            filas_total += len(filas)
            if not j.get("meta", {}).get("hasMore"):
                break
            page += 1
            time.sleep(PAUSE_SECONDS)
    print(f"{ciclo}: {filas_total:,} rows in {page} page(s) -> {destino}")
    return destino


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ciclos", nargs="+", default=CICLOS, help="School years, e.g. 2024-2025")
    args = parser.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with requests.Session() as sesion:
        sesion.headers["User-Agent"] = "asistente-matricula-mx (educational project)"
        for ciclo in args.ciclos:
            descargar_ciclo(sesion, ciclo)
            time.sleep(PAUSE_SECONDS)


if __name__ == "__main__":
    main()
