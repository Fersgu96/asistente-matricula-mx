"""Checks that SQL written by the model is a single read-only query over the allowed tables.

The Databricks token used by the assistant can write data, so this check is what keeps the
assistant read-only. The SQL is parsed, not searched with regular expressions: a parser can't be
fooled by comments, unusual spacing or keywords hidden inside strings.
"""

import sqlglot
from sqlglot import exp

from .esquema import TABLAS_PERMITIDAS

LIMITE_FILAS = 200


class SQLNoPermitido(ValueError):
    """The query is not a single read-only SELECT over the allowed tables."""


def validar(sql: str) -> str:
    """Return a safe version of the query, or raise SQLNoPermitido."""
    try:
        sentencias = sqlglot.parse(sql, read="databricks")
    except sqlglot.errors.ParseError as e:
        raise SQLNoPermitido(f"SQL could not be parsed: {e}") from e

    sentencias = [s for s in sentencias if s is not None]
    if len(sentencias) != 1:
        raise SQLNoPermitido(f"Exactly one statement is allowed, got {len(sentencias)}")
    consulta = sentencias[0]

    if not isinstance(consulta, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise SQLNoPermitido(f"Only SELECT queries are allowed, got {consulta.key.upper()}")

    # Anything that writes or changes state, anywhere in the tree (e.g. inside a CTE)
    prohibidos = (exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter, exp.Command)
    if any(consulta.find_all(*prohibidos)):
        raise SQLNoPermitido("The query contains a statement that modifies data")

    nombres_cte = {cte.alias_or_name.lower() for cte in consulta.find_all(exp.CTE)}
    for tabla in consulta.find_all(exp.Table):
        partes = [tabla.catalog, tabla.db, tabla.name]
        nombre = ".".join(p for p in partes if p).lower()
        if nombre in nombres_cte:
            continue
        if nombre not in TABLAS_PERMITIDAS:
            raise SQLNoPermitido(f"Table not allowed: {nombre}")

    # Cap the size of the answer even if the model forgot to
    if consulta.args.get("limit") is None:
        consulta = consulta.limit(LIMITE_FILAS)
    return consulta.sql(dialect="databricks")
