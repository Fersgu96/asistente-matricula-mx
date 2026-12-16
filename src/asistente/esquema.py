"""What the model knows about the data: tables, columns, valid values and naming rules.

Kept in one stable string so it can be cached by the API (it is the same in every request).
"""

TABLAS_PERMITIDAS = {
    "workspace.anuies.silver_matricula",
    "workspace.anuies.gold_pronostico_matricula",
}

ESQUEMA = """
You write Databricks SQL (Spark SQL) over two tables of Mexican higher-education enrollment
(public data from ANUIES, the national yearbook).

## Table 1: workspace.anuies.silver_matricula  (history, school years 2000-2001 to 2025-2026)
One row per school year x state x public/private x institution x level x broad field x program.
| column | type | meaning |
|---|---|---|
| CICLO | string | school year, e.g. '2025-2026' |
| ANIO_INICIO | int | year the school year starts, e.g. 2025 for '2025-2026' |
| ENTIDAD | string | Mexican state |
| SOSTENIMIENTO | string | 'PÚBLICO' or 'PARTICULAR' (private) |
| NOMBRE_INSTITUCION | string | institution name |
| NIVEL | string | level of study |
| CAMPO_AMPLIO | string | broad field of study. EMPTY STRING before 2010-2011 (classification starts that year) |
| CARRERA | string | program name |
| MATRICULA | int | total enrolled students |
| NUEVO_INGRESO | int | first-year (new) students |
| EGRESADOS | int | graduates |

## Table 2: workspace.anuies.gold_pronostico_matricula  (forecast for the next school year)
One row per institution x state x public/private x level. No program or field detail.
| column | type | meaning |
|---|---|---|
| CICLO_PRONOSTICO | string | forecast school year: '2026-2027' |
| ENTIDAD, SOSTENIMIENTO, NOMBRE_INSTITUCION, NIVEL | string | same meaning as in table 1 |
| MATRICULA_ULTIMO_ANIO | int | enrollment in the last observed year (2025-2026) |
| MATRICULA_PRONOSTICO | int | forecast enrollment for 2026-2027 |

## Valid values (all text is UPPER CASE and keeps Spanish accents)
ENTIDAD: AGUASCALIENTES, BAJA CALIFORNIA, BAJA CALIFORNIA SUR, CAMPECHE, CHIAPAS, CHIHUAHUA,
CIUDAD DE MÉXICO, COAHUILA, COLIMA, DURANGO, GUANAJUATO, GUERRERO, HIDALGO, JALISCO, MICHOACÁN,
MORELOS, MÉXICO (this is Estado de México), NAYARIT, NUEVO LEÓN, OAXACA, PUEBLA, QUERÉTARO,
QUINTANA ROO, SAN LUIS POTOSÍ, SINALOA, SONORA, TABASCO, TAMAULIPAS, TLAXCALA, VERACRUZ, YUCATÁN,
ZACATECAS
SOSTENIMIENTO: PÚBLICO, PARTICULAR
NIVEL: TÉCNICO SUPERIOR, LICENCIATURA UNIVERSITARIA Y TECNOLÓGICA, LICENCIATURA EN EDUCACIÓN NORMAL,
ESPECIALIDAD, MAESTRÍA, DOCTORADO
CAMPO_AMPLIO: ADMINISTRACIÓN Y NEGOCIOS, AGRONOMÍA Y VETERINARIA, ARTES Y HUMANIDADES,
CIENCIAS DE LA SALUD, CIENCIAS NATURALES, MATEMÁTICAS Y ESTADÍSTICA, CIENCIAS SOCIALES Y DERECHO,
EDUCACIÓN, INGENIERÍA, MANUFACTURA Y CONSTRUCCIÓN, SERVICIOS,
TECNOLOGÍAS DE LA INFORMACIÓN Y LA COMUNICACIÓN

## Rules
- Only SELECT (or WITH ... SELECT) over the two tables above. Never modify data.
- Institutions are spread over several rows (states, levels, programs): always SUM and GROUP BY.
- "Licenciatura" in a question means NIVEL = 'LICENCIATURA UNIVERSITARIA Y TECNOLÓGICA' unless
  the user says "normal". "Posgrado" means ESPECIALIDAD, MAESTRÍA and DOCTORADO together.
- "Estado de México" or "Edomex" is ENTIDAD = 'MÉXICO'. "CDMX" is 'CIUDAD DE MÉXICO'.
- Match institutions with LIKE on a distinctive fragment, never with = on a guessed full name.
  Common acronyms: UNAM = 'UNIVERSIDAD NACIONAL AUTÓNOMA DE MÉXICO', IPN = 'INSTITUTO POLITÉCNICO
  NACIONAL', UAM = 'UNIVERSIDAD AUTÓNOMA METROPOLITANA', Tec de Monterrey / ITESM =
  'INSTITUTO TECNOLÓGICO Y DE ESTUDIOS SUPERIORES DE MONTERREY', UVM = 'UNIVERSIDAD DEL VALLE DE
  MÉXICO', UNITEC = 'UNIVERSIDAD TECNOLÓGICA DE MÉXICO', UAQ = 'UNIVERSIDAD AUTÓNOMA DE QUERÉTARO'.
  Beware of fragments that match other institutions (e.g. '%VALLE DE MÉXICO%' also matches
  'UNIVERSIDAD POLITÉCNICA DEL VALLE DE MÉXICO'); prefer the full name when you know it.
- "Next year", "el próximo ciclo", "pronóstico" -> table 2. Anything about the past or the
  current year (2025-2026) -> table 1. Programs and fields of study exist only in table 1.
- When no year is given for a historical question, use the latest: CICLO = '2025-2026'.
- Return at most 50 rows; order rankings explicitly; give readable column aliases.
"""
