"""Web app for the project: ask the assistant, explore the data and the forecast.

Usage (from the project root):
    streamlit run app/app.py
"""

import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
load_dotenv(RAIZ / ".env")

from src.asistente import databricks_sql  # noqa: E402
from src.asistente.asistente import preguntar  # noqa: E402

S = "workspace.anuies.silver_matricula"
G = "workspace.anuies.gold_pronostico_matricula"

EJEMPLOS = [
    "¿Cuántos alumnos tendrá la UNAM el próximo ciclo?",
    "¿Cuáles son los 5 estados con más alumnos en 2025-2026?",
    "¿En cuánto cayó el nuevo ingreso nacional entre 2019-2020 y 2020-2021?",
    "¿Qué institución particular tiene más alumnos en Querétaro?",
]

st.set_page_config(page_title="Matrícula de educación superior en México", page_icon="🎓", layout="wide")


@st.cache_data(ttl=3600, show_spinner="Consultando Databricks…")
def consulta(sql: str) -> pd.DataFrame:
    df = pd.DataFrame(databricks_sql.ejecutar(sql))
    # Databricks returns sums as Decimal objects; charts need plain numbers
    for columna in df.columns:
        if df[columna].map(lambda v: hasattr(v, "as_tuple")).any():
            df[columna] = df[columna].astype(float)
    return df


def grafica_lineas(df: pd.DataFrame, columnas: dict[str, str]) -> alt.Chart:
    """Lines per school year; columnas maps column -> label. Y axis starts at zero."""
    largo = df.melt(id_vars="ciclo", value_vars=list(columnas), var_name="serie", value_name="alumnos")
    largo["serie"] = largo["serie"].map(columnas)
    return (
        alt.Chart(largo)
        .mark_line(point=True)
        .encode(
            x=alt.X("ciclo:O", title="Ciclo escolar", axis=alt.Axis(labelAngle=-45)),
            y=alt.Y("alumnos:Q", title="Alumnos", scale=alt.Scale(domainMin=0), axis=alt.Axis(format=",.0f")),
            color=alt.Color("serie:N", title=None, legend=alt.Legend(orient="top")),
            tooltip=["ciclo", "serie", alt.Tooltip("alumnos:Q", format=",.0f")],
        )
        .properties(height=320)
    )


def fmt(n: float) -> str:
    return f"{n:,.0f}"


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Sobre el proyecto")
    st.markdown(
        "Datos públicos del **Anuario ANUIES** (2000-2026) en Databricks, un pronóstico "
        "validado fuera de muestra y un asistente que responde con SQL."
    )
    st.metric("Exactitud del asistente", "43 / 45",
              help="Evaluación con 45 preguntas de respuesta conocida, 14 de ellas difíciles a propósito")
    st.metric("Error del pronóstico (WAPE)", "11.3 %", delta="-0.4 pts vs. ingenuo", delta_color="inverse")
    st.markdown("[Código en GitHub](https://github.com/Fersgu96/asistente-matricula-mx)")

st.title("🎓 Matrícula de educación superior en México")

tab_pregunta, tab_explorar, tab_pronostico = st.tabs(["Pregúntale a los datos", "Explorar", "Pronóstico 2026-2027"])

# ---------------------------------------------------------------- ask
with tab_pregunta:
    st.caption("Escribe una pregunta en español. El asistente genera el SQL, lo ejecuta en modo "
               "solo lectura y responde con la cifra. Cada pregunta usa la API de Claude.")
    columnas = st.columns(len(EJEMPLOS))
    for columna, ejemplo in zip(columnas, EJEMPLOS):
        if columna.button(ejemplo, use_container_width=True):
            st.session_state["pregunta"] = ejemplo

    pregunta = st.text_input("Tu pregunta", key="pregunta", placeholder="¿Cuántos alumnos tiene la UVM?")
    if st.button("Preguntar", type="primary", disabled=not pregunta):
        with st.spinner("Pensando y consultando…"):
            resultado = preguntar(pregunta)
        st.success(resultado.respuesta)
        if resultado.sql:
            with st.expander("Ver el SQL que se ejecutó"):
                st.code(resultado.sql, language="sql")
            if resultado.filas:
                st.dataframe(pd.DataFrame(resultado.filas), use_container_width=True, hide_index=True)

# ---------------------------------------------------------------- explore
with tab_explorar:
    nacional = consulta(f"""
        SELECT ANIO_INICIO AS anio, CICLO AS ciclo, SUM(MATRICULA) AS matricula, SUM(NUEVO_INGRESO) AS nuevo_ingreso,
               SUM(EGRESADOS) AS egresados
        FROM {S} GROUP BY ANIO_INICIO, CICLO ORDER BY ANIO_INICIO""")
    ultimo, previo = nacional.iloc[-1], nacional.iloc[-2]

    c1, c2, c3 = st.columns(3)
    c1.metric("Matrícula 2025-2026", fmt(ultimo.matricula),
              f"{ultimo.matricula / previo.matricula - 1:+.1%} vs. ciclo anterior")
    c2.metric("Nuevo ingreso", fmt(ultimo.nuevo_ingreso),
              f"{ultimo.nuevo_ingreso / previo.nuevo_ingreso - 1:+.1%}")
    c3.metric("Egresados", fmt(ultimo.egresados), f"{ultimo.egresados / previo.egresados - 1:+.1%}")

    st.subheader("Matrícula nacional por ciclo")
    st.altair_chart(grafica_lineas(nacional, {"matricula": "Matrícula"}), use_container_width=True)
    st.caption("El nuevo ingreso cayó 8% en 2020-2021 (pandemia) y tardó dos ciclos en recuperarse.")
    st.altair_chart(grafica_lineas(nacional, {"nuevo_ingreso": "Nuevo ingreso", "egresados": "Egresados"}),
                    use_container_width=True)

    st.subheader("Por estado, 2025-2026")
    estados = consulta(f"""
        SELECT ENTIDAD AS estado, SUM(MATRICULA) AS matricula,
               SUM(CASE WHEN SOSTENIMIENTO = 'PARTICULAR' THEN MATRICULA ELSE 0 END) / SUM(MATRICULA) AS pct_particular
        FROM {S} WHERE CICLO = '2025-2026' GROUP BY ENTIDAD ORDER BY matricula DESC""")
    barras = (
        alt.Chart(estados)
        .mark_bar()
        .encode(
            x=alt.X("matricula:Q", title="Alumnos", scale=alt.Scale(domainMin=0), axis=alt.Axis(format=",.0f")),
            # Without labelOverlap=False Altair hides every other state name when they don't fit
            y=alt.Y("estado:N", title=None, sort="-x", axis=alt.Axis(labelOverlap=False, labelLimit=220)),
            tooltip=["estado", alt.Tooltip("matricula:Q", format=",.0f", title="Alumnos"),
                     alt.Tooltip("pct_particular:Q", format=".0%", title="En particulares")],
        )
        .properties(height=alt.Step(26))  # a fixed height per bar, so every name has room
    )
    st.altair_chart(barras, use_container_width=True)

# ---------------------------------------------------------------- forecast
with tab_pronostico:
    st.caption("Pronóstico por institución, estado, tipo y nivel. Modelo validado en 8 años fuera de "
               "muestra (2018-2025): le gana al pronóstico ingenuo en los 8.")
    pron = consulta(f"""
        SELECT NOMBRE_INSTITUCION AS institucion, ENTIDAD AS estado, SOSTENIMIENTO AS tipo,
               SUM(MATRICULA_ULTIMO_ANIO) AS matricula_2025, SUM(MATRICULA_PRONOSTICO) AS pronostico_2026
        FROM {G} GROUP BY ALL""")
    pron["cambio"] = pron.pronostico_2026 - pron.matricula_2025

    total_hoy, total_pron = pron.matricula_2025.sum(), pron.pronostico_2026.sum()
    st.metric("Total nacional 2026-2027", fmt(total_pron), f"{total_pron / total_hoy - 1:+.2%} vs. 2025-2026")

    filtro_estado = st.multiselect("Estado", sorted(pron.estado.unique()))
    busqueda = st.text_input("Buscar institución", placeholder="VALLE DE MÉXICO")
    vista = pron
    if filtro_estado:
        vista = vista[vista.estado.isin(filtro_estado)]
    if busqueda:
        vista = vista[vista.institucion.str.contains(busqueda.upper(), regex=False)]
    st.dataframe(
        vista.sort_values("pronostico_2026", ascending=False).head(200),
        use_container_width=True, hide_index=True,
        column_config={
            "matricula_2025": st.column_config.NumberColumn("Matrícula 2025-2026", format="localized"),
            "pronostico_2026": st.column_config.NumberColumn("Pronóstico 2026-2027", format="localized"),
            "cambio": st.column_config.NumberColumn("Cambio", format="localized"),
        },
    )
