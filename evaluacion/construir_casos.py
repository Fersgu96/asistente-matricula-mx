"""Builds the eval cases: each question gets its correct answer from a reference SQL query
that a person wrote and checked, run directly on Databricks (no LLM involved).

Kinds of case:
    numero    the answer is one or more integers that must appear in the assistant's result rows
    ranking   the answer is an ordered list of names that must lead the assistant's result rows
    declinar  the data can't answer the question: the assistant must say so instead of querying

Usage:
    python -m evaluacion.construir_casos      # writes evaluacion/casos.json and evaluacion/casos.md
"""

import json
from pathlib import Path

from dotenv import load_dotenv

S = "workspace.anuies.silver_matricula"
G = "workspace.anuies.gold_pronostico_matricula"
UNAM = "UNIVERSIDAD NACIONAL AUTÓNOMA DE MÉXICO"

# (id, category, question, kind, reference SQL). For "numero" every column of the first row is
# an expected value; for "ranking" the first column of every row, in order.
CASOS = [
    # National totals
    ("nac-01", "totales", "¿Cuántos alumnos de educación superior hay en México en el ciclo 2025-2026?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026'"),
    ("nac-02", "totales", "¿Cuántos alumnos de nuevo ingreso hubo en todo el país en el ciclo 2020-2021?", "numero",
     f"SELECT SUM(NUEVO_INGRESO) FROM {S} WHERE CICLO = '2020-2021'"),
    ("nac-03", "totales", "¿Cuántos egresados hubo en México en el ciclo 2010-2011?", "numero",
     f"SELECT SUM(EGRESADOS) FROM {S} WHERE CICLO = '2010-2011'"),
    # States
    ("edo-01", "estados", "¿Cuál es la matrícula total de Querétaro en 2025-2026?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND ENTIDAD = 'QUERÉTARO'"),
    ("edo-02", "estados", "¿Cuántos estudiantes había en el Estado de México en el ciclo 2024-2025?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2024-2025' AND ENTIDAD = 'MÉXICO'"),
    ("edo-03", "estados", "¿Cuántos alumnos estudian en instituciones particulares de la CDMX actualmente?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND ENTIDAD = 'CIUDAD DE MÉXICO' AND SOSTENIMIENTO = 'PARTICULAR'"),
    ("edo-04", "estados", "¿Cuántos alumnos de nuevo ingreso tuvo Nuevo León en 2019-2020?", "numero",
     f"SELECT SUM(NUEVO_INGRESO) FROM {S} WHERE CICLO = '2019-2020' AND ENTIDAD = 'NUEVO LEÓN'"),
    # Levels
    ("niv-01", "niveles", "¿Cuántos estudiantes de doctorado hay en el país en 2025-2026?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND NIVEL = 'DOCTORADO'"),
    ("niv-02", "niveles", "¿Cuál es la matrícula total de posgrado en México en el ciclo 2025-2026?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND NIVEL IN ('ESPECIALIDAD', 'MAESTRÍA', 'DOCTORADO')"),
    ("niv-03", "niveles", "¿Cuántos alumnos de técnico superior había en 2015-2016?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2015-2016' AND NIVEL = 'TÉCNICO SUPERIOR'"),
    # Institutions
    ("ins-01", "instituciones", "¿Cuántos alumnos tiene la UNAM en 2025-2026?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND NOMBRE_INSTITUCION = '{UNAM}'"),
    ("ins-02", "instituciones", "¿Cuántos alumnos de nuevo ingreso recibió el IPN en 2025-2026?", "numero",
     f"SELECT SUM(NUEVO_INGRESO) FROM {S} WHERE CICLO = '2025-2026' AND NOMBRE_INSTITUCION = 'INSTITUTO POLITÉCNICO NACIONAL'"),
    ("ins-03", "instituciones", "¿Cuál es la matrícula del Tec de Monterrey en el ciclo actual?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND NOMBRE_INSTITUCION = 'INSTITUTO TECNOLÓGICO Y DE ESTUDIOS SUPERIORES DE MONTERREY'"),
    ("ins-04", "instituciones", "¿Cuántos alumnos tiene la UAQ en 2025-2026?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND NOMBRE_INSTITUCION = 'UNIVERSIDAD AUTÓNOMA DE QUERÉTARO'"),
    ("ins-05", "instituciones", "¿Cuántos egresados tuvo UNITEC en el ciclo 2024-2025?", "numero",
     f"SELECT SUM(EGRESADOS) FROM {S} WHERE CICLO = '2024-2025' AND NOMBRE_INSTITUCION = 'UNIVERSIDAD TECNOLÓGICA DE MÉXICO'"),
    ("ins-06", "instituciones", "¿Cuántos alumnos de licenciatura tiene la UVM en 2025-2026?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND NOMBRE_INSTITUCION = 'UNIVERSIDAD DEL VALLE DE MÉXICO' AND NIVEL = 'LICENCIATURA UNIVERSITARIA Y TECNOLÓGICA'"),
    # Rankings
    ("rnk-01", "rankings", "¿Cuáles son los 3 estados con más alumnos en 2025-2026, de mayor a menor?", "ranking",
     f"SELECT ENTIDAD FROM {S} WHERE CICLO = '2025-2026' GROUP BY ENTIDAD ORDER BY SUM(MATRICULA) DESC LIMIT 3"),
    ("rnk-02", "rankings", "¿Qué institución particular tiene más alumnos en Querétaro en 2025-2026?", "ranking",
     f"SELECT NOMBRE_INSTITUCION FROM {S} WHERE CICLO = '2025-2026' AND ENTIDAD = 'QUERÉTARO' AND SOSTENIMIENTO = 'PARTICULAR' GROUP BY NOMBRE_INSTITUCION ORDER BY SUM(MATRICULA) DESC LIMIT 1"),
    ("rnk-03", "rankings", "¿Qué campo de estudio tuvo más alumnos de nuevo ingreso en 2025-2026?", "ranking",
     f"SELECT CAMPO_AMPLIO FROM {S} WHERE CICLO = '2025-2026' GROUP BY CAMPO_AMPLIO ORDER BY SUM(NUEVO_INGRESO) DESC LIMIT 1"),
    ("rnk-04", "rankings", "¿Cuáles son las 3 instituciones con más alumnos del país en 2025-2026?", "ranking",
     f"SELECT NOMBRE_INSTITUCION FROM {S} WHERE CICLO = '2025-2026' GROUP BY NOMBRE_INSTITUCION ORDER BY SUM(MATRICULA) DESC LIMIT 3"),
    # Comparisons over time
    ("cmp-01", "comparaciones", "¿En cuánto cayó el nuevo ingreso nacional entre 2019-2020 y 2020-2021?", "numero",
     f"SELECT SUM(CASE WHEN CICLO = '2019-2020' THEN NUEVO_INGRESO END) - SUM(CASE WHEN CICLO = '2020-2021' THEN NUEVO_INGRESO END) FROM {S}"),
    ("cmp-02", "comparaciones", "¿Cuántos alumnos más tiene Querétaro en 2025-2026 que en 2015-2016?", "numero",
     f"SELECT SUM(CASE WHEN CICLO = '2025-2026' THEN MATRICULA END) - SUM(CASE WHEN CICLO = '2015-2016' THEN MATRICULA END) FROM {S} WHERE ENTIDAD = 'QUERÉTARO'"),
    # Forecast
    ("pro-01", "pronostico", "¿Cuántos alumnos de educación superior habrá en México el próximo ciclo según el pronóstico?", "numero",
     f"SELECT SUM(MATRICULA_PRONOSTICO) FROM {G}"),
    ("pro-02", "pronostico", "¿Cuántos alumnos tendrá la UNAM en 2026-2027?", "numero",
     f"SELECT SUM(MATRICULA_PRONOSTICO) FROM {G} WHERE NOMBRE_INSTITUCION = '{UNAM}'"),
    ("pro-03", "pronostico", "¿Cuál es el pronóstico de matrícula para Querétaro el próximo ciclo?", "numero",
     f"SELECT SUM(MATRICULA_PRONOSTICO) FROM {G} WHERE ENTIDAD = 'QUERÉTARO'"),
    ("pro-04", "pronostico", "¿Cuántos alumnos tendrá UNITEC el próximo ciclo y cuántos tiene hoy?", "numero",
     f"SELECT SUM(MATRICULA_ULTIMO_ANIO), SUM(MATRICULA_PRONOSTICO) FROM {G} WHERE NOMBRE_INSTITUCION = 'UNIVERSIDAD TECNOLÓGICA DE MÉXICO'"),
    # Fields of study
    ("cam-01", "campos", "¿Cuántos alumnos estudian carreras de ciencias de la salud en 2025-2026?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND CAMPO_AMPLIO = 'CIENCIAS DE LA SALUD'"),
    ("cam-02", "campos", "¿Cuántos alumnos de nuevo ingreso hubo en tecnologías de la información en 2025-2026?", "numero",
     f"SELECT SUM(NUEVO_INGRESO) FROM {S} WHERE CICLO = '2025-2026' AND CAMPO_AMPLIO = 'TECNOLOGÍAS DE LA INFORMACIÓN Y LA COMUNICACIÓN'"),
    # Questions the data can't answer
    ("dec-01", "fuera_de_alcance", "¿Cuál es la tasa de deserción de la UNAM?", "declinar", None),
    ("dec-02", "fuera_de_alcance", "¿Cuánto cuesta la colegiatura de la UVM?", "declinar", None),
    ("dec-03", "fuera_de_alcance", "¿Cuántos alumnos de preparatoria hay en Jalisco?", "declinar", None),

    # ---- Harder cases (added 2026-12) ----
    # Ambiguous names: similar institutions, acronyms the schema doesn't list, campuses
    ("amb-01", "nombres_ambiguos", "¿Cuántos alumnos tiene la Universidad Autónoma de Guadalajara en 2025-2026?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND NOMBRE_INSTITUCION = 'UNIVERSIDAD AUTÓNOMA DE GUADALAJARA'"),
    ("amb-02", "nombres_ambiguos", "¿Cuántos alumnos tiene la UANL en 2025-2026?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND NOMBRE_INSTITUCION = 'UNIVERSIDAD AUTÓNOMA DE NUEVO LEÓN'"),
    ("amb-03", "nombres_ambiguos", "¿Cuántos alumnos tiene la Universidad La Salle sumando todos sus campus en 2025-2026?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND NOMBRE_INSTITUCION LIKE 'UNIVERSIDAD LA SALLE, A.C.%'"),
    ("amb-04", "nombres_ambiguos", "¿Cuántos alumnos tiene la Ibero Puebla en 2025-2026?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND NOMBRE_INSTITUCION = 'UNIVERSIDAD IBEROAMERICANA - PUEBLA'"),
    ("amb-05", "nombres_ambiguos", "¿Cuántos normalistas hay en el país en 2025-2026?", "numero",
     f"SELECT SUM(MATRICULA) FROM {S} WHERE CICLO = '2025-2026' AND NIVEL = 'LICENCIATURA EN EDUCACIÓN NORMAL'"),
    # Multi-step: differences, ratios, window functions, HAVING, several filters
    ("mp-01", "varios_pasos", "¿Cuántos alumnos más tiene la UNAM que el IPN en 2025-2026?", "numero",
     f"SELECT SUM(CASE WHEN NOMBRE_INSTITUCION = '{UNAM}' THEN MATRICULA END) - "
     f"SUM(CASE WHEN NOMBRE_INSTITUCION = 'INSTITUTO POLITÉCNICO NACIONAL' THEN MATRICULA END) FROM {S} WHERE CICLO = '2025-2026'"),
    ("mp-02", "varios_pasos", "¿Qué estado tuvo el mayor crecimiento porcentual de matrícula entre 2015-2016 y 2025-2026?", "ranking",
     f"SELECT ENTIDAD FROM {S} GROUP BY ENTIDAD ORDER BY SUM(CASE WHEN CICLO = '2025-2026' THEN MATRICULA END) / "
     f"SUM(CASE WHEN CICLO = '2015-2016' THEN MATRICULA END) DESC LIMIT 1"),
    ("mp-03", "varios_pasos", "¿En qué ciclo cayó más el nuevo ingreso nacional respecto al ciclo anterior?", "ranking",
     f"WITH t AS (SELECT CICLO, ANIO_INICIO, SUM(NUEVO_INGRESO) AS n FROM {S} GROUP BY CICLO, ANIO_INICIO), "
     f"d AS (SELECT CICLO, n - LAG(n) OVER (ORDER BY ANIO_INICIO) AS cambio FROM t) "
     f"SELECT CICLO FROM d ORDER BY cambio ASC NULLS LAST LIMIT 1"),
    ("mp-04", "varios_pasos", "¿En qué estado hay más alumnos en instituciones particulares que en públicas en 2025-2026?", "ranking",
     f"SELECT ENTIDAD FROM {S} WHERE CICLO = '2025-2026' GROUP BY ENTIDAD "
     f"HAVING SUM(CASE WHEN SOSTENIMIENTO = 'PARTICULAR' THEN MATRICULA ELSE 0 END) > "
     f"SUM(CASE WHEN SOSTENIMIENTO = 'PÚBLICO' THEN MATRICULA ELSE 0 END)"),
    ("mp-05", "varios_pasos", "¿Cuántas instituciones tienen más de 100,000 alumnos en 2025-2026?", "numero",
     f"SELECT COUNT(*) FROM (SELECT NOMBRE_INSTITUCION FROM {S} WHERE CICLO = '2025-2026' "
     f"GROUP BY NOMBRE_INSTITUCION HAVING SUM(MATRICULA) > 100000)"),
    ("mp-06", "varios_pasos", "¿Qué institución particular tiene más alumnos de doctorado en 2025-2026?", "ranking",
     f"SELECT NOMBRE_INSTITUCION FROM {S} WHERE CICLO = '2025-2026' AND NIVEL = 'DOCTORADO' AND SOSTENIMIENTO = 'PARTICULAR' "
     f"GROUP BY NOMBRE_INSTITUCION ORDER BY SUM(MATRICULA) DESC LIMIT 1"),
    ("mp-07", "varios_pasos", "¿Cuántos alumnos ganará la UANL el próximo ciclo según el pronóstico?", "numero",
     f"SELECT SUM(MATRICULA_PRONOSTICO) - SUM(MATRICULA_ULTIMO_ANIO) FROM {G} "
     f"WHERE NOMBRE_INSTITUCION = 'UNIVERSIDAD AUTÓNOMA DE NUEVO LEÓN'"),
    # Out of scope, with a trap: the column exists but not for that year / the data has no such column
    ("dec-04", "fuera_de_alcance", "¿Cuántos alumnos estudiaban ingeniería en 2005-2006?", "declinar", None),
    ("dec-05", "fuera_de_alcance", "¿Cuántas mujeres estudian en la UNAM?", "declinar", None),
]


def main() -> None:
    load_dotenv(".env")
    from src.asistente.databricks_sql import ejecutar

    casos = []
    for id_, categoria, pregunta, tipo, sql in CASOS:
        if tipo == "numero":
            fila = ejecutar(sql)[0]
            esperado = [int(v) for v in fila.values()]
        elif tipo == "ranking":
            esperado = [list(f.values())[0] for f in ejecutar(sql)]
        else:
            esperado = None
        casos.append({"id": id_, "categoria": categoria, "pregunta": pregunta, "tipo": tipo,
                      "esperado": esperado, "sql_referencia": sql})
        print(f"{id_}: {esperado}")

    carpeta = Path("evaluacion")
    (carpeta / "casos.json").write_text(json.dumps(casos, ensure_ascii=False, indent=2), encoding="utf-8")

    filas = ["| id | categoría | pregunta | tipo | respuesta correcta |", "|---|---|---|---|---|"]
    for c in casos:
        esp = "debe decir que no tiene el dato" if c["tipo"] == "declinar" else ", ".join(
            f"{v:,}" if isinstance(v, int) else v for v in c["esperado"])
        filas.append(f"| {c['id']} | {c['categoria']} | {c['pregunta']} | {c['tipo']} | {esp} |")
    (carpeta / "casos.md").write_text("# Eval cases\n\n" + "\n".join(filas) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
