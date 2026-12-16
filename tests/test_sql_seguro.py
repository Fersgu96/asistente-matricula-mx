"""The read-only guard: what it must let through and what it must block."""

import pytest

from src.asistente.sql_seguro import SQLNoPermitido, validar

SILVER = "workspace.anuies.silver_matricula"
GOLD = "workspace.anuies.gold_pronostico_matricula"


@pytest.mark.parametrize("sql", [
    f"SELECT ENTIDAD, SUM(MATRICULA) AS m FROM {SILVER} GROUP BY ENTIDAD ORDER BY m DESC",
    f"WITH t AS (SELECT * FROM {GOLD}) SELECT SUM(MATRICULA_PRONOSTICO) FROM t",
    f"SELECT * FROM {SILVER} -- ; DROP TABLE x",  # the DROP is only a comment
])
def test_permite_consultas_de_lectura(sql):
    assert validar(sql).upper().startswith(("SELECT", "WITH"))


@pytest.mark.parametrize("sql", [
    f"DROP TABLE {SILVER}",
    f"SELECT 1; DELETE FROM {SILVER}",
    f"INSERT INTO {SILVER} SELECT * FROM {SILVER}",
    "SELECT * FROM workspace.default.otra_tabla",
    f"SELECT 1 AS a FROM {SILVER} UNION ALL SELECT 1 FROM system.information_schema.tables",
])
def test_bloquea_escrituras_y_otras_tablas(sql):
    with pytest.raises(SQLNoPermitido):
        validar(sql)


def test_agrega_limite_si_falta():
    assert "LIMIT 200" in validar(f"SELECT * FROM {SILVER}")
