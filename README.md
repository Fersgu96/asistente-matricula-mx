# Enrollment Analytics Assistant (Mexico)

An end-to-end project on **public higher-education enrollment data from Mexico (ANUIES)**:
data engineering, forecasting, and an LLM assistant that answers questions in natural
language — with a measured accuracy.

> Work in progress. Status of each stage is tracked in the roadmap below.

## What it does

1. **Ingestion** — downloads the public ANUIES enrollment yearbooks and loads them into
   Delta tables on Databricks.
2. **Forecasting** — projects enrollment by institution and program, validated with
   out-of-sample backtesting and tracked with MLflow.
3. **Serving layer** — publishes curated tables to Snowflake, transformed and tested with dbt.
4. **LLM assistant** — turns a question such as *"Which engineering programs grew the most in
   Querétaro?"* into read-only SQL, runs it, and answers with the figure. It also explains
   how each forecast is built (RAG over the model documentation).
5. **Evaluation** — a fixed set of questions with known answers, used to measure and improve
   the assistant's accuracy.

## Stack

Python · PySpark · Databricks (Delta Lake, Workflows, MLflow) · Snowflake · dbt ·
Claude API · Streamlit · Docker

## Repository layout

```
data/          raw and processed data (not versioned; created by the scripts)
notebooks/     exploration and Databricks notebooks
src/ingesta/   download and load of the source data
src/pronostico/ forecasting and backtesting
src/asistente/ LLM assistant (text-to-SQL + RAG)
evaluacion/    question set and accuracy results
docs/          architecture diagram and model documentation
```

## Roadmap

- [x] Repository setup
- [ ] Ingestion of ANUIES data into Delta tables
- [ ] Forecast with backtesting and MLflow tracking
- [ ] LLM assistant: text-to-SQL
- [ ] LLM assistant: RAG over model documentation
- [ ] Evaluation set and accuracy report
- [ ] Snowflake + dbt serving layer
- [ ] Streamlit app and Docker image

## Running locally

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
copy .env.example .env         # then fill in your keys
```

## Data

Source: ANUIES, *Anuario Estadístico de Educación Superior* (public data).
No personal data is used in this project.

## Author

Fernando Sánchez Gómez Urquiza — [linkedin.com/in/fernando-sanchez-gu](https://www.linkedin.com/in/fernando-sanchez-gu)
