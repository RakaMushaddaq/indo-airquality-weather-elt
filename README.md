# Indo Air Quality & Weather ELT Pipeline

[![Daily ELT Pipeline](https://github.com/RakaMushaddaq/indo-airquality-weather-elt/actions/workflows/daily_pipeline.yml/badge.svg)](https://github.com/RakaMushaddaq/indo-airquality-weather-elt/actions/workflows/daily_pipeline.yml)

**Tech Stack:** Python · DuckDB · SQL · Parquet · GitHub Actions · Open-Meteo API

**Live Dashboard:** [indo-airquality-weather.streamlit.app](https://indo-airquality-weather.streamlit.app/)

Automated end-to-end ELT data pipeline that ingests daily hourly weather and air quality metrics for 5 Indonesian cities (**Magelang, Yogyakarta, Semarang, Jakarta, and Surabaya**), processes them through a **Medallion Architecture (`Bronze → Silver → Gold`)** using pure **DuckDB SQL**, validates output with **16 automated data quality checks**, and runs on a daily cloud schedule via **GitHub Actions**.

---

## Architecture

```text
Open-Meteo API (Weather & Air Quality JSON, WIB / Asia/Jakarta)
        │
        ▼  [1. Extract — src/extract.py]
   Bronze Layer  ──► data/bronze/{weather,air_quality}/YYYY-MM-DD.json
        │
        ▼  [Normalize & Cast Schema — DuckDB]
   Silver Layer  ──► data/silver/weather_air_quality_YYYY-MM-DD.parquet
        │
        ▼  [2. Transform — src/transform.py + sql/*.sql]
   Gold Layer    ──► data/gold/mart_daily_city.parquet
                 ──► data/gold/mart_hourly_pattern.parquet
                 ──► data/gold/warehouse.duckdb (local only, gitignored)
        │
        ▼  [3. Validate — src/validate.py]
   16 Hard Checks + Observability Warnings (blocks commit on failure)
        │
        ▼  [4. Orchestrate — .github/workflows/daily_pipeline.yml]
   Runs daily at 07:15 WIB (00:15 UTC) on ubuntu-latest
```

---

## Medallion Layers

| Layer | Path | Format | Description |
| :--- | :--- | :--- | :--- |
| **Bronze** | `data/bronze/` | JSON | Raw daily API snapshots per city for weather and air quality (reprocessable source of truth). |
| **Silver** | `data/silver/` | Parquet | Flattened, explicitly typed hourly records (`city`, `observed_at`, `temperature_c`, `humidity_pct`, `precipitation_mm`, `pm2_5`, `pm10`, `ingested_at_wib`). |
| **Gold** | `data/gold/` | Parquet | Analytics-ready marts: daily city summary with pollution ranking and 7-day rolling PM2.5 average (`mart_daily_city`), plus hourly city patterns (`mart_hourly_pattern`). |

---

## Data Quality & Engineering Notes

- **Idempotent daily loads:** Rerunning `src/extract.py` for the same date overwrites that date's Bronze/Silver partition instead of duplicating records, reinforced by `ROW_NUMBER()` deduplication in `sql/01_stg_weather_aq.sql`.
- **Automated blocking tests (`src/validate.py`):** 16 hard checks run before every automated commit (3 non-empty table checks plus 13 rules covering `NOT NULL` keys, grain uniqueness, accepted city/status values, physical value ranges, and 24-hour completeness per city). Any failure exits with code `1` and stops the push.
- **Data limitation observation:** On the `2026-12-29` snapshot, `src/validate.py` flagged a non-blocking `[WARN]` because **Magelang** and **Yogyakarta** shared an identical daily mean PM2.5 (`66.57` µg/m³) while recording different temperatures. This likely reflects Open-Meteo's coarser air quality model grid resolution compared to its weather forecast grid.
- **Zero-cost, lightweight stack:** Runs comfortably without local Docker or heavy Spark clusters. `warehouse.duckdb` is rebuilt quickly during runs and excluded from Git, while compact Gold Parquet outputs remain versioned for downstream serving.

---

## Project Structure

```text
indo-airquality-weather-elt/
├── .github/
│   └── workflows/
│       └── daily_pipeline.yml      # Daily GitHub Actions cron (07:15 WIB)
├── data/
│   ├── bronze/                     # Raw JSON snapshots by date
│   ├── silver/                     # Cleaned hourly Parquet partitions
│   └── gold/                       # Gold marts (Parquet committed, .duckdb ignored)
├── sql/
│   ├── 01_stg_weather_aq.sql       # Staging view: dedup, time_of_day, AQ category
│   ├── 02_mart_daily_city.sql      # Daily summary, pollution rank, 7d rolling PM2.5
│   └── 03_mart_hourly_pattern.sql  # Hourly average profile per city (00–23 WIB)
├── src/
│   ├── extract.py                  # Open-Meteo ingestion → Bronze & Silver
│   ├── transform.py                # Executes SQL models → DuckDB & Gold Parquet
│   └── validate.py                 # 16 hard checks + observability warnings
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Run Locally (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python src/extract.py
python src/transform.py
python src/validate.py
```

---

## Roadmap

- [x] **Stage 1:** Open-Meteo ingestion into Bronze (JSON) and Silver (Parquet)
- [x] **Stage 2:** DuckDB SQL modeling (Staging & Gold marts) and 16 automated data quality checks
- [x] **Stage 3:** Daily cloud automation with GitHub Actions and live status badge
- [x] **Stage 4:** Public interactive dashboard with Streamlit Community Cloud
