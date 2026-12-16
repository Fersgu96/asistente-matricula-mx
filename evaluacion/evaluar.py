"""Runs the assistant over the eval cases and grades every answer.

Two metrics per case:
    dato_correcto       the correct number(s) or ranking appear in the rows Databricks returned
    respuesta_correcta  dato_correcto, and the final text also states the number(s)
For "declinar" cases both metrics pass when the assistant refuses instead of querying.

Results are written per case as soon as it finishes, so a crash keeps what already ran and a
re-run skips finished cases. Failures of the harness itself (API or network errors) go to
errores.jsonl, never to the score.

Usage:
    python -m evaluacion.evaluar --variante baseline            # all cases
    python -m evaluacion.evaluar --variante baseline --solo 3   # pilot: first 3 cases
"""

import argparse
import json
import math
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import anthropic
from dotenv import load_dotenv

from src.asistente.asistente import preguntar

CARPETA = Path("evaluacion")
PRECIOS = {"claude-opus-5-5": (4.00, 20.00)}  # USD per million tokens (input, output)
EN_PARALELO = 4


def _normalizar(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(sin_acentos.upper().split())


def _enteros_en_filas(filas: list[dict]) -> set[int]:
    """Absolute values: "cayó en 117,709" and a difference column of -117709 are the same answer."""
    numeros = set()
    for fila in filas:
        for v in fila.values():
            if isinstance(v, (int, Decimal)) or (isinstance(v, float) and v.is_integer()):
                numeros.add(abs(int(v)))
    return numeros


def _texto_menciona(texto: str, n: int) -> bool:
    # "108,428", "108 428" and "108428" all count; then look for the digits as a whole number
    solo_digitos = re.sub(r"(?<=\d)[,\s.](?=\d{3}\b)", "", texto)
    return re.search(rf"(?<!\d){n}(?!\d)", solo_digitos) is not None


def calificar(caso: dict, r) -> dict:
    if caso["tipo"] == "declinar":
        ok = r.declino and r.sql is None
        return {"dato_correcto": float(ok), "respuesta_correcta": float(ok)}
    if r.declino or not r.filas:
        return {"dato_correcto": 0.0, "respuesta_correcta": 0.0}

    if caso["tipo"] == "numero":
        dato = all(abs(n) in _enteros_en_filas(r.filas) for n in caso["esperado"])
        texto = dato and all(_texto_menciona(r.respuesta, abs(n)) for n in caso["esperado"])
    else:  # ranking: row i must contain the i-th expected name
        esperados = [_normalizar(x) for x in caso["esperado"]]
        dato = len(r.filas) >= len(esperados) and all(
            any(_normalizar(v) == esperado for v in r.filas[i].values())
            for i, esperado in enumerate(esperados)
        )
        texto = dato  # names are often shortened in prose (UNAM): the rows are the check
    return {"dato_correcto": float(dato), "respuesta_correcta": float(texto)}


def costo(modelos: list[str], entrada: int, salida: int) -> float:
    precio_in, precio_out = PRECIOS[modelos[0]]
    return (entrada * precio_in + salida * precio_out) / 1_000_000


def correr_caso(caso: dict, cliente: anthropic.Anthropic) -> dict:
    inicio = time.time()
    r = preguntar(caso["pregunta"], cliente)
    otros = sorted(set(r.modelos) - {"claude-opus-5-5"})
    if otros:  # a fallback model answered: the result isn't comparable
        raise RuntimeError(f"Served by an unexpected model: {otros}")
    return {
        "id": caso["id"], "categoria": caso["categoria"], "tipo": caso["tipo"],
        "pregunta": caso["pregunta"], "esperado": caso["esperado"],
        "grade": calificar(caso, r),
        "sql": r.sql, "declino": r.declino, "respuesta": r.respuesta, "filas": r.filas[:20], "intentos": r.intentos,
        "error_sql": r.error, "modelo": r.modelos[0] if r.modelos else None,
        "tokens_entrada": r.tokens_entrada, "tokens_salida": r.tokens_salida,
        "costo_usd": round(costo(r.modelos, r.tokens_entrada, r.tokens_salida), 5) if r.modelos else 0.0,
        "latencia_s": round(time.time() - inicio, 1),
    }


def _leer(archivo: Path) -> list[dict]:
    """One row per case: if a case was run twice, the first run counts."""
    filas, vistos = [], set()
    if archivo.exists():
        for linea in archivo.read_text(encoding="utf-8").splitlines():
            if linea.strip():
                fila = json.loads(linea)
                if fila["id"] not in vistos:
                    vistos.add(fila["id"])
                    filas.append(fila)
    return filas


def intervalo(aciertos: int, n: int) -> tuple[float, float]:
    """95% Wilson interval for a pass rate."""
    if n == 0:
        return (0.0, 0.0)
    z, p = 1.96, aciertos / n
    centro = (p + z * z / (2 * n)) / (1 + z * z / n)
    margen = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (centro - margen, centro + margen)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--variante", default="baseline")
    parser.add_argument("--solo", type=int, help="run only the first N cases (pilot)")
    parser.add_argument("--recalificar", action="store_true",
                        help="grade the saved answers again (after fixing the grader); no API calls")
    args = parser.parse_args()

    load_dotenv(".env")
    casos = json.loads((CARPETA / "casos.json").read_text(encoding="utf-8"))
    if args.solo:
        casos = casos[: args.solo]

    salida = CARPETA / "resultados" / args.variante
    salida.mkdir(parents=True, exist_ok=True)
    archivo = salida / "results.jsonl"

    if args.recalificar:
        por_id = {c["id"]: c for c in casos}
        filas = _leer(archivo)
        for f in filas:
            guardado = SimpleNamespace(sql=f["sql"], filas=f["filas"], respuesta=f["respuesta"],
                                       declino=f.get("declino", f["sql"] is None))
            f["grade"] = calificar(por_id[f["id"]], guardado)
        archivo.write_text("".join(json.dumps(f, ensure_ascii=False, default=str) + "\n" for f in filas),
                           encoding="utf-8")
        resumen(filas, casos)
        return

    # Two runs writing the same file would pay twice and mix rows: allow only one at a time
    candado = salida / ".corriendo"
    try:
        candado.touch(exist_ok=False)
    except FileExistsError:
        raise SystemExit(f"Another run is using {salida}. If none is, delete {candado}.")
    try:
        correr(casos, archivo, salida)
    finally:
        candado.unlink()
    resumen(_leer(archivo), casos)


def correr(casos: list[dict], archivo: Path, salida: Path) -> None:
    hechos = {f["id"] for f in _leer(archivo)}
    pendientes = [c for c in casos if c["id"] not in hechos]
    print(f"{len(pendientes)} cases to run ({len(hechos)} already done)")

    cliente = anthropic.Anthropic()
    with ThreadPoolExecutor(EN_PARALELO) as pool:
        futuros = {pool.submit(correr_caso, c, cliente): c for c in pendientes}
        for futuro in as_completed(futuros):
            caso = futuros[futuro]
            try:
                fila = futuro.result()
            except Exception as e:  # harness failure: logged apart, never scored
                with (salida / "errores.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"id": caso["id"], "error": f"{type(e).__name__}: {e}"}) + "\n")
                print(f"  {caso['id']}: ERROR {e}")
                continue
            with archivo.open("a", encoding="utf-8") as f:
                f.write(json.dumps(fila, ensure_ascii=False, default=str) + "\n")
            g = fila["grade"]
            print(f"  {fila['id']}: dato={g['dato_correcto']:.0f} respuesta={g['respuesta_correcta']:.0f} "
                  f"${fila['costo_usd']:.4f} {fila['latencia_s']}s")



def resumen(filas: list[dict], casos: list[dict]) -> None:
    ids = {c["id"] for c in casos}
    filas = [f for f in filas if f["id"] in ids]
    n = len(filas)
    for metrica in ("dato_correcto", "respuesta_correcta"):
        aciertos = int(sum(f["grade"][metrica] for f in filas))
        bajo, alto = intervalo(aciertos, n)
        print(f"{metrica}: {aciertos}/{n} = {aciertos / n:.1%}  (95% CI {bajo:.0%}-{alto:.0%})")
    print(f"cost ${sum(f['costo_usd'] for f in filas):.3f} | "
          f"median latency {sorted(f['latencia_s'] for f in filas)[n // 2]}s")


if __name__ == "__main__":
    main()
