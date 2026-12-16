"""Text-to-SQL assistant over the ANUIES enrollment tables.

A fixed pipeline, not an agent: the code decides every step and the model fills in two of them.

    question -> [Claude] SQL -> validate (read-only) -> run on Databricks -> [Claude] answer
                       ^                                         |
                       +------ one retry with the error ---------+

Usage:
    python -m src.asistente.asistente "¿Cuántos alumnos tendrá la UNAM el próximo ciclo?"
"""

import json
import sys
from dataclasses import dataclass, field

import anthropic
from dotenv import load_dotenv

from . import databricks_sql, sql_seguro
from .esquema import ESQUEMA

MODELO = "claude-opus-5-5"
MAX_FILAS_A_RESPUESTA = 50  # rows sent to the model to write the answer

FORMATO_SQL = {
    "type": "json_schema",
    "schema": {
        "type": "object",
        "properties": {
            "se_puede_responder": {
                "type": "boolean",
                "description": "false if the data can't answer the question",
            },
            "sql": {"type": "string", "description": "the query; empty if it can't be answered"},
            "motivo": {"type": "string", "description": "one sentence: approach, or why it can't be answered"},
        },
        "required": ["se_puede_responder", "sql", "motivo"],
        "additionalProperties": False,
    },
}

INSTRUCCIONES_RESPUESTA = """You answer questions about Mexican higher-education enrollment.
You receive the user's question, the SQL that was run and its result rows.
Answer in Spanish, in two to four sentences, using only numbers that appear in the rows.
Format numbers with thousands separators. Say which school year the figure refers to.
Write plain text: no Markdown, no asterisks.
If the rows are empty or don't answer the question, say so plainly; never invent figures."""


@dataclass
class Resultado:
    pregunta: str
    respuesta: str
    sql: str | None = None
    filas: list[dict] = field(default_factory=list)
    intentos: int = 0
    error: str | None = None
    declino: bool = False  # the model said the data can't answer the question
    modelos: list[str] = field(default_factory=list)  # model that served each call
    tokens_entrada: int = 0
    tokens_salida: int = 0


def _llamar(cliente: anthropic.Anthropic, resultado: Resultado, **kwargs) -> str:
    """One request; returns the text of the answer and records the model and token usage.
    Falls back to another model on a refusal."""
    respuesta = cliente.beta.messages.create(
        model=MODELO,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        **kwargs,
    )
    resultado.modelos.append(respuesta.model)
    resultado.tokens_entrada += respuesta.usage.input_tokens
    resultado.tokens_salida += respuesta.usage.output_tokens
    if respuesta.stop_reason == "refusal":
        raise RuntimeError("The model declined the request")
    return next(b.text for b in respuesta.content if b.type == "text")


def _generar_sql(cliente: anthropic.Anthropic, resultado: Resultado, mensajes: list[dict]) -> dict:
    texto = _llamar(
        cliente,
        resultado,
        system=ESQUEMA,
        messages=mensajes,
        output_config={"effort": "medium", "format": FORMATO_SQL},
    )
    return json.loads(texto)


def preguntar(pregunta: str, cliente: anthropic.Anthropic | None = None) -> Resultado:
    cliente = cliente or anthropic.Anthropic()
    mensajes = [{"role": "user", "content": pregunta}]
    resultado = Resultado(pregunta=pregunta, respuesta="")

    for intento in (1, 2):
        resultado.intentos = intento
        plan = _generar_sql(cliente, resultado, mensajes)
        if not plan["se_puede_responder"]:
            resultado.declino = True
            resultado.respuesta = f"No puedo responder eso con estos datos: {plan['motivo']}"
            return resultado
        try:
            resultado.sql = sql_seguro.validar(plan["sql"])
            resultado.filas = databricks_sql.ejecutar(resultado.sql)
            resultado.error = None
            break
        except Exception as e:  # invalid or failed SQL: give the model one chance to fix it
            resultado.error = f"{type(e).__name__}: {e}"
            mensajes += [
                {"role": "assistant", "content": json.dumps(plan, ensure_ascii=False)},
                {"role": "user", "content": f"That query failed: {resultado.error}\nFix it and try again."},
            ]
    else:
        resultado.respuesta = f"No pude obtener los datos: {resultado.error}"
        return resultado

    filas = json.dumps(resultado.filas[:MAX_FILAS_A_RESPUESTA], ensure_ascii=False, default=str)
    resultado.respuesta = _llamar(
        cliente,
        resultado,
        system=INSTRUCCIONES_RESPUESTA,
        messages=[{
            "role": "user",
            "content": f"Question: {pregunta}\n\nSQL:\n{resultado.sql}\n\nRows ({len(resultado.filas)}):\n{filas}",
        }],
        output_config={"effort": "low"},
    )
    return resultado


def main() -> None:
    load_dotenv()
    if len(sys.argv) < 2:
        sys.exit('Usage: python -m src.asistente.asistente "your question"')
    r = preguntar(" ".join(sys.argv[1:]))
    print(r.respuesta)
    if r.sql:
        print(f"\n--- SQL ({r.intentos} attempt(s)) ---\n{r.sql}")


if __name__ == "__main__":
    main()
