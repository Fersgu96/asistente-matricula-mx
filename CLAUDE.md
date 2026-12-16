# Instrucciones para Claude — asistente-matricula-mx

Proyecto de portafolio: matrícula pública de educación superior en México (ANUIES, 2000-2026).
El [README](README.md) describe qué hace y los resultados; este archivo describe **cómo trabajar
en él** y las decisiones que no hay que deshacer.

## Cómo trabajar conmigo

- **En español.** La práctica de inglés está en pausa hasta que yo la retome.
- **Paso a paso.** Estoy aprendiendo Git, Databricks, Snowflake y dbt: un paso a la vez, con el
  comando y qué hace. **Los comandos de Git los corro yo** (rama → commit → push → PR → merge →
  `switch main` → `pull` → borrar la rama local y la remota).
- **Las claves y tokens NUNCA van en el chat.** Van en `.env` (ignorado por Git). Para revisar
  `.env`, verifica solo el formato, sin imprimir los valores.
- **Nada de datos de ningún empleador**, ni anonimizados. Solo datos públicos de ANUIES.
- **Llamadas pagadas a la API de Claude** (evaluación completa, pruebas en lote): pregúntame antes.
- Antes de cada commit, `git status`: que no entre `.env`, `*.p8`, `*.pem` ni nada de `data/`.

## Arquitectura

```
ANUIES (endpoint JSON) -> data/raw/anuies/*.csv
  -> Databricks: bronze -> silver -> gold_pronostico_matricula (MLflow)
  -> Asistente LLM (texto a SQL, solo lectura) -> evaluación (45 casos, 43/45)
  -> Snowflake RAW -> dbt (staging + 2 marts, 21 pruebas)
  -> App Streamlit (+ Dockerfile)
```

| Pieza | Dónde |
|---|---|
| Descarga | `src/ingesta/descarga_anuies.py` — POST a `https://anuario.anuies.mx/`, `action=consulta`, paginado `pageSize=3000`, 1 s entre llamadas |
| Bronze / silver | `notebooks/01_bronze_silver_anuies.py` — catálogo `workspace.anuies`, volumen `raw` |
| Pronóstico | `notebooks/02_pronostico_matricula.py` |
| Asistente | `src/asistente/` (`esquema.py`, `sql_seguro.py`, `databricks_sql.py`, `asistente.py`) |
| Evaluación | `evaluacion/` (`casos.json`, `evaluar.py`, `results.jsonl`) |
| Snowflake | `snowflake/00_setup.sql`, `src/ingesta/carga_snowflake.py` |
| dbt | `dbt/` — se corre con `python dbt/run_dbt.py build` desde `.venv-dbt` |
| App | `app/app.py`, `Dockerfile`, `.dockerignore` |

## Decisiones que NO hay que deshacer (y por qué)

- **Silver agrega por llave.** La fuente repite programas con espacio inicial
  (`" LICENCIATURA EN TURISMO"`); tras el `trim` chocan. Se suman y una guarda verifica que el
  total nacional de cada ciclo no cambie. Control: bronze 770,217 filas; 2025-2026 = 5,760,478.
- **`CAMPO_AMPLIO` viene vacío antes de 2010-2011.** Es la fuente, no un error.
- **Pronóstico:** `HistGradientBoostingRegressor` que predice la **razón de crecimiento**
  (recortada a [0, 3]) **ponderada por tamaño**. Sin ponderar perdía contra el naive (−8.6% de
  sesgo).
- **`early_stopping=False`, `max_iter=30`.** Con early stopping la partición de validación depende
  del orden de filas y Databricks y la laptop daban cifras distintas con los mismos datos.
  `max_iter` se eligió con 2018-2021 y se confirmó con 2022-2025. `scikit-learn==1.10.0` fijado.
  Resultado: WAPE 11.30%, gana al naive 8 de 8 años, total 2026-2027 = 5,857,593.
- **Asistente:**
  - Modelo `claude-opus-5-5` vía `client.beta.messages.create` con
    `betas=["server-side-fallback-2026-07-01"]` y `fallbacks="default"`.
  - Revisa `stop_reason == "refusal"`.
  - Paso SQL con salida estructurada (`se_puede_responder`, `sql`, `motivo`); un reintento con el
    error.
  - Paso de respuesta con effort `low`, texto plano.
- **SQL de solo lectura en dos capas:** token de Databricks con alcance *BI Tools* + `sql_seguro.py`
  (sqlglot: un solo SELECT, tablas permitidas, `LIMIT 200`). Tiene 9 pruebas; no relajarlo.
- **Evaluación:** la verdad viene de SQL escrito a mano, no de un LLM. El calificador compara
  **valores absolutos** (el asistente puede devolver −117,709 y decir "bajó 117,709").
  `--recalificar` recalifica sin llamar a la API. Hay un candado (`.corriendo`) para no correrla
  dos veces a la vez.
- **Casos difíciles (14, `amb-*`, `mp-*`, `dec-04/05`): 12/14.** Los dos fallos se quedan como
  están, a propósito: `amb-03` (La Salle) es un fallo real; `dec-04` (ingeniería 2005-2006) es
  debatible porque el asistente respondió razonablemente con `CARRERA`. No reescribir un caso
  después de ver el resultado para que pase.
- **`CAMPO_AMPLIO` antes de 2010-2011 es NULL**, no cadena vacía (`esquema.py` dice "EMPTY
  STRING"). No se ha corregido para no mover la línea base; corregirlo sería una variante nueva.
- **Snowflake:**
  - Rol `ANUIES_DEV`, warehouse `ANUIES_WH` (XS, se pausa a los 60 s), base `ANUIES` con esquemas
    `RAW` y `ANALYTICS`.
  - Autenticación por **par de llaves** (JWT), sin contraseña. La llave privada vive **fuera del
    repo**.
  - Con llave, el usuario de conexión es el **LOGIN_NAME** (el correo), no el nombre corto.
  - En Snowsight usar *Run All*, no Ctrl+Enter (corre una sola sentencia).
  - Un usuario con punto en el nombre necesita identificador entre comillas.
- **dbt:** las participaciones se calculan con `::float` (la división `NUMBER` truncaba y sumaban
  0.999995). Argumentos de pruebas genéricas bajo `arguments:`.
- **App:** convertir `Decimal` a `float` y usar Altair con `domainMin=0` y el ciclo como eje
  ordinal; si no, salen ejes negativos y años con comas. En barras horizontales, altura por barra
  (`alt.Step`) y `labelOverlap=False`; si no, Altair oculta un nombre de cada dos.

## Errores que ya me pasaron

- `No module named 'src'` → no estaba en la carpeta del proyecto. Los comandos `python -m ...` se
  corren desde la raíz del repo.
- `copy .env.example .env` **otra vez** borró mis claves. Se copia una sola vez.
- `git add` antes de crear la rama: se arregla con `git switch -c <rama>` (los cambios se van con
  uno).
- Aviso de CRLF al hacer `git add` en Windows: es normal.
- `JWT token is invalid` en Snowflake con la llave bien registrada → el reloj de Windows iba
  38 s adelantado. Se arregla en Configuración → Hora → *Sincronizar ahora*.
- `Invalid Public key` al registrar la llave → copiar el SQL del chat reemplazó la llave en el
  portapapeles. Mejor que la terminal arme el SQL completo con la llave adentro.
- `openssl` no se reconoce en PowerShell → no está en el PATH; usar
  `C:\Program Files\Git\usr\bin\openssl.exe`.
- `python` abría la Microsoft Store → apagar los alias de `python.exe` en Configuración →
  Aplicaciones → Alias de ejecución de aplicaciones.
- Docker: *Virtualization is disabled in firmware* → activar Intel Virtualization Technology en
  la BIOS (ThinkPad: F1 → Security → Virtualization).

## Pendiente

- [x] **Docker:** Docker Desktop + WSL instalados, `docker build` y `docker run --env-file .env`
  verificados (2026-12-16).
- [x] **Claves nuevas en esta laptop** (2026-12-16): API de Claude, token de Databricks (alcance
  *BI Tools*) y par de llaves de Snowflake en `C:\Users\Fer\.snowflake\` (fuera del repo).
- [x] Revocar el token viejo de Databricks y reemplazar la llave pública de Snowflake.
- [x] Borrar la clave vieja de la API de Claude en console.anthropic.com.
- [x] Casos de evaluación más difíciles (nombres ambiguos, comparaciones de varios pasos): 12/14.
- [x] Etiquetas de la gráfica por estado arregladas (`labelOverlap=False`, `alt.Step(26)`), imagen
  de Docker reconstruida y capturas rehechas con 43 / 45, más `app_estados.png`.
- [x] Capturas de la app en `docs/` y en el README (`app_explorar`, `app_pregunta`,
  `app_pronostico`, `app_estados`).
- [x] CV y LinkedIn actualizados con este proyecto (2026-12-16). Los CVs se generan en `cv/`, que
  está excluido solo en esta laptop (`.git/info/exclude`) y nunca se sube.
