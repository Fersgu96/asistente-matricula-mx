# Enrollment Analytics Assistant (Mexico)

An end-to-end data project on **25 years of public higher-education enrollment in Mexico**
(ANUIES yearbook, 2000-2026): a Databricks lakehouse, an enrollment forecast validated
out of sample, and an LLM assistant that answers questions in Spanish with SQL — measured at
**43/45 correct answers** on a hand-built evaluation set that includes deliberately hard cases.

```
"¿Cuántos alumnos tendrá la UVM el próximo ciclo y cuántos tiene hoy?"

En el ciclo 2025-2026 la Universidad del Valle de México tiene 108,428 alumnos.
Para el ciclo 2026-2027 el pronóstico estima 110,578 alumnos, unos 2,150 más.
```

![Streamlit app: national enrollment per school year](docs/app_explorar.png)

## Results

| Component | Result |
|---|---|
| Data | 26 school years, 770,217 rows, 13,525 institution series; national totals reconciled to the source in every year |
| Forecast | WAPE **11.3%** vs 11.7% for the naive baseline; beats it in **8 of 8** backtest years (2018-2025); national bias +0.5% |
| LLM assistant | **43/45** correct on both metrics (95% CI 85%-99%), 31/31 on the base set and 12/14 on the hard set; ~$0.019 and 5.8 s per question |
| Warehouse | Snowflake + dbt: 3 models, **21/21 data tests**, totals reconciled with Databricks |
| Safety | Read-only: least-privilege token + a SQL parser that blocks any write (9 unit tests) |

## Architecture

```mermaid
flowchart LR
    A[ANUIES yearbook<br/>public JSON endpoint] -->|Python download| B[26 CSV files]
    B -->|Unity Catalog volume| C[(bronze_matricula<br/>Delta)]
    C -->|typing + quality checks| D[(silver_matricula<br/>Delta)]
    D -->|gradient boosting<br/>+ walk-forward backtest| E[(gold_pronostico_matricula<br/>Delta)]
    D --> F[LLM assistant]
    E --> F
    G[MLflow] -.tracks.- E
    U([user question]) --> F --> R([answer + SQL])
```

## 1. Data: bronze and silver on Databricks

- The ANUIES yearbook has no downloadable files: the page loads data from an internal JSON
  endpoint. [`descarga_anuies.py`](src/ingesta/descarga_anuies.py) sends the same request,
  pages through it politely (1 s between calls) and saves one CSV per school year.
- [`01_bronze_silver_anuies.py`](notebooks/01_bronze_silver_anuies.py) loads them into Delta:
  bronze keeps the raw text plus source file and load time; silver types and cleans it.
- **Quality checks stop the notebook before writing.** One caught a real defect: the source
  lists some programs twice, once with a leading space (`" LICENCIATURA EN TURISMO"`).
  After trimming they share a key, so they are merged — and a second check confirms the
  national totals didn't change.

## 2. Forecast with walk-forward backtesting

[`02_pronostico_matricula.py`](notebooks/02_pronostico_matricula.py) predicts next year's
enrollment for each institution × state × public/private × level.

- **Out of sample:** to predict each year from 2018 to 2025, a model only sees earlier years.
- **Metric:** WAPE (Σ|error| / Σ actual), so large institutions weigh more.
- **Compared against simple baselines**, all logged to MLflow:

| Model | Avg. WAPE | National total bias | Years better than naive |
|---|---|---|---|
| naive (next year = this year) | 11.7% | −1.2% | — |
| national growth rate | 11.9% | +1.6% | — |
| **gradient boosting (growth ratio, size-weighted)** | **11.3%** | **+0.5%** | **8 / 8** |

What made the difference:
- **Train on what you're measured on.** The first version trained unweighted, lost to the naive
  baseline and underestimated the national total by 8.6%. Weighting by institution size fixed it.
- **Reproducibility.** Databricks and a laptop gave different forecasts from identical inputs
  (proven with a data fingerprint). Cause: early stopping picks a random validation split
  that depends on row order. Early stopping was turned off and the number of trees fixed
  (chosen on 2018-2021 only, confirmed on 2022-2025); library versions are pinned and logged.
  Now any row order gives the same result.

Forecast for 2026-2027: **5,857,593 students** nationally (+1.7%).

## 3. LLM assistant: text-to-SQL

[`src/asistente/`](src/asistente/) answers questions in Spanish over the silver and gold tables.
It is a fixed pipeline, not an agent — the code controls every step:

```
question -> [Claude] SQL -> read-only check -> Databricks SQL warehouse -> [Claude] answer
                 ^                                     |
                 +-------- one retry with the error ---+
```

- **Context:** the model gets the schema, valid values (states, levels, fields) and naming
  rules (UNAM, IPN, "Edomex" = `MÉXICO`) in [`esquema.py`](src/asistente/esquema.py).
- **Two security layers:** the Databricks token has the *BI Tools* scope only, and
  [`sql_seguro.py`](src/asistente/sql_seguro.py) parses each query and accepts only one SELECT
  over the two allowed tables (no `DROP`, `INSERT`, multiple statements or other tables — even
  hidden inside CTEs or comments). It also adds a row limit.
- **Structured output:** the SQL step returns JSON (`sql`, `se_puede_responder`, `motivo`), so
  the assistant can decline questions the data can't answer instead of inventing numbers.
- **Secrets** live in `.env`, never in the repository.

## 4. Evaluation

[`evaluacion/`](evaluacion/) measures the assistant on 45 questions
([list](evaluacion/casos.md)). **Correct answers come from SQL written and checked by hand**,
run on Databricks — no LLM involved in the ground truth.

- **Base set (31):** national totals, states, levels, institutions, rankings, comparisons over
  time, forecast, fields of study, and 3 questions outside the data that it must refuse.
- **Hard set (14), added once the base set reached 100%:** ambiguous names (similar
  institutions, acronyms the schema doesn't list, campuses), multi-step questions (percent
  growth, year-over-year change with window functions, `HAVING`, forecast minus current), and
  two refusals with a trap.

| Metric | What it checks | Base | Hard | Total |
|---|---|---|---|---|
| Data correct | the expected number or ranking is in the rows Databricks returned | 31/31 | 12/14 | **43/45** |
| Answer correct | …and the final sentence states it | 31/31 | 12/14 | **43/45** |

The two failures, read one by one:

- **La Salle, all campuses (real miss).** It matched `'%LA SALLE%'` and so added 71 students of
  the *Escuela Normal La Salle*: 33,596 instead of 33,525. It even said in its answer that those
  71 might not belong to the university, but didn't remove them.
- **Engineering in 2005-2006 (a debatable case).** The case expected a refusal, because fields
  of study aren't classified before 2010-2011. The assistant instead summed programs whose name
  contains "ingeniería" (520,786) and stated that limitation. It is a reasonable answer to a
  question that turned out to be answerable; it is kept as a failure rather than rewriting the
  case after seeing the result.

- The grader was tested before any paid run: perfect answers score 31/31, empty or constant
  answers 0/31.
- **The only failure in the first run of the base set was the grader's, not the assistant's.** "How much did
  new enrollment drop?" — the assistant answered "fell by 117,709" (correct) while its SQL
  returned −117,709. The grader now compares magnitudes, and saved answers were re-graded
  without new API calls (`--recalificar`).
- An accidental second run gave a free repetition: all 28 repeated questions got identical grades.

## 5. Snowflake + dbt: the same data as a tested warehouse

The 26 CSV files are also loaded into Snowflake as raw text
([`carga_snowflake.py`](src/ingesta/carga_snowflake.py)), and a [dbt project](dbt/) builds the
analytics layer on top, with every transformation versioned and tested:

```
ANUIES.RAW.matricula_anuies -> stg_anuies__matricula (view) -> mart_matricula_institucion (table)
                                                            -> mart_matricula_entidad (table)
```

- **21 data tests, all passing** (`dbt build` reports 24 nodes: 3 models + 21 tests): keys
  unique at every layer, valid values for levels and public/private, ranges for years and
  shares, plus three custom checks:
  - cleaning conserves the totals of every school year (raw = staging);
  - state shares add up to 1 within each school year;
  - **cross-platform reconciliation:** the 2025-2026 national total in Snowflake equals the
    one computed in Databricks (5,760,478).
- The shares test caught a real issue: Snowflake's default `NUMBER` division keeps 6 decimals,
  so the shares added up to 0.999995. The ratios are now computed as `FLOAT`.
- **Least privilege again:** a dedicated role and an X-Small warehouse that pauses after 60 s
  ([`00_setup.sql`](snowflake/00_setup.sql)); key-pair authentication, no passwords.

## 6. Web app

[`app/app.py`](app/app.py) is a Streamlit app with three tabs:

- **Ask the data:** type a question in Spanish; the app shows the answer, the SQL that ran and
  the rows it returned.
- **Explore:** national enrollment, new students and graduates per school year (the 2020-2021
  pandemic drop is visible), and enrollment per state.
- **Forecast 2026-2027:** the forecast per institution, searchable and filterable by state.

| Ask the data | Forecast 2026-2027 |
|---|---|
| ![Ask the data tab](docs/app_pregunta.png) | ![Forecast tab](docs/app_pronostico.png) |

![Explore tab: enrollment per state, 2025-2026](docs/app_estados.png)

```powershell
streamlit run app/app.py
```

A [`Dockerfile`](Dockerfile) packages the app without data or secrets: credentials are passed
at run time. The image runs as a non-root user, and both the build and the run are verified.

```powershell
docker build -t asistente-matricula .
docker run --rm -p 8501:8501 --env-file .env asistente-matricula
```

## Run it

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # once; then fill in your keys
```

| Step | Command |
|---|---|
| Download the data | `python -m src.ingesta.descarga_anuies` |
| Bronze, silver, forecast | import `notebooks/*.py` into Databricks and *Run all* |
| Ask a question | `python -m src.asistente.asistente "¿Cuántos alumnos tiene la UNAM?"` |
| Unit tests | `python -m pytest tests` |
| Evaluation | `python -m evaluacion.evaluar --variante baseline` |
| Load raw data into Snowflake | `python -m src.ingesta.carga_snowflake` |
| Build and test the dbt models | `python dbt/run_dbt.py build` |

## Stack

Python · PySpark · Databricks (Delta Lake, Unity Catalog, serverless SQL, MLflow) ·
Snowflake · dbt · Streamlit · scikit-learn · Claude API · sqlglot · pytest

## Roadmap

- [x] Ingestion of ANUIES data into Delta tables
- [x] Forecast with walk-forward backtest and MLflow tracking
- [x] LLM assistant: text-to-SQL with a read-only guard
- [x] Evaluation set and accuracy report
- [x] Harder evaluation cases (12/14)
- [x] Snowflake + dbt layer with 21 data tests
- [x] Streamlit app
- [x] Docker image (build and run verified)

## Data

Source: ANUIES, *Anuario Estadístico de la Población Escolar en Educación Superior*
(public data, SEP Formato 911). No personal data is used.

## Author

Fernando Sánchez Gómez Urquiza — [linkedin.com/in/fernando-sanchez-gu](https://www.linkedin.com/in/fernando-sanchez-gu)
