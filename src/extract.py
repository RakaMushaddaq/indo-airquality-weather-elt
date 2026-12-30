from datetime import datetime, timedelta, timezone
from pathlib import Path
import json

import duckdb
import requests

WIB = timezone(timedelta(hours=7))
BASE_DIR = Path(__file__).resolve().parent.parent
BRONZE_WEATHER_DIR = BASE_DIR / "data" / "bronze" / "weather"
BRONZE_AQ_DIR = BASE_DIR / "data" / "bronze" / "air_quality"
SILVER_DIR = BASE_DIR / "data" / "silver"

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

CITIES = {
    "Magelang": {"lat": -7.4797, "lon": 110.2177},
    "Yogyakarta": {"lat": -7.7956, "lon": 110.3695},
    "Semarang": {"lat": -6.9667, "lon": 110.4167},
    "Jakarta": {"lat": -6.2088, "lon": 106.8456},
    "Surabaya": {"lat": -7.2575, "lon": 112.7521},
}


def fetch_json(url: str, lat: float, lon: float, hourly_vars: str, target_date: str) -> dict:
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": hourly_vars,
        "timezone": "Asia/Jakarta",
        "start_date": target_date,
        "end_date": target_date,
    }
    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()
    return response.json()


def save_bronze(folder: Path, target_date: str, payload: dict) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    out_path = folder / f"{target_date}.json"
    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return out_path


def build_silver_rows(
    weather_raw: dict,
    aq_raw: dict,
    target_date: str,
    ingested_at: str,
) -> list[dict]:
    rows = []
    for city in CITIES:
        w_hourly = weather_raw[city].get("hourly", {})
        aq_hourly = aq_raw[city].get("hourly", {})

        aq_times = aq_hourly.get("time", [])
        aq_index = {t: i for i, t in enumerate(aq_times)}

        w_times = w_hourly.get("time", [])
        temps = w_hourly.get("temperature_2m", [])
        hums = w_hourly.get("relative_humidity_2m", [])
        precs = w_hourly.get("precipitation", [])
        pm25_list = aq_hourly.get("pm2_5", [])
        pm10_list = aq_hourly.get("pm10", [])

        for i, obs_time in enumerate(w_times):
            j = aq_index.get(obs_time)
            rows.append(
                {
                    "city": city,
                    "observed_at": obs_time,
                    "date": target_date,
                    "temperature_c": temps[i] if i < len(temps) else None,
                    "humidity_pct": hums[i] if i < len(hums) else None,
                    "precipitation_mm": precs[i] if i < len(precs) else None,
                    "pm2_5": pm25_list[j] if (j is not None and j < len(pm25_list)) else None,
                    "pm10": pm10_list[j] if (j is not None and j < len(pm10_list)) else None,
                    "ingested_at_wib": ingested_at,
                }
            )
    return rows


def write_silver_parquet(rows: list[dict], target_date: str) -> Path:
    SILVER_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = SILVER_DIR / f"{target_date}.tmp.json"
    parquet_path = SILVER_DIR / f"weather_air_quality_{target_date}.parquet"

    tmp_path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")

    con = duckdb.connect()
    try:
        # Cast skema eksplisit agar tipe kolom konsisten antar file harian
        con.execute(
            f"""
            COPY (
                SELECT
                    CAST(city AS VARCHAR) AS city,
                    CAST(observed_at AS TIMESTAMP) AS observed_at,
                    CAST(date AS DATE) AS date,
                    CAST(temperature_c AS DOUBLE) AS temperature_c,
                    CAST(humidity_pct AS DOUBLE) AS humidity_pct,
                    CAST(precipitation_mm AS DOUBLE) AS precipitation_mm,
                    CAST(pm2_5 AS DOUBLE) AS pm2_5,
                    CAST(pm10 AS DOUBLE) AS pm10,
                    CAST(ingested_at_wib AS TIMESTAMP) AS ingested_at_wib
                FROM read_json_auto('{tmp_path.as_posix()}')
                ORDER BY city, observed_at
            ) TO '{parquet_path.as_posix()}' (FORMAT PARQUET)
            """
        )

        summary = con.execute(
            f"""
            SELECT
                city,
                COUNT(*) AS total_jam,
                ROUND(AVG(temperature_c), 1) AS avg_suhu_c,
                ROUND(AVG(pm2_5), 1) AS avg_pm25
            FROM read_parquet('{parquet_path.as_posix()}')
            GROUP BY city
            ORDER BY avg_pm25 DESC
            """
        ).fetchall()

        print(f"\nRingkasan data tanggal {target_date} ({parquet_path.name}):")
        for city, total_jam, avg_suhu, avg_pm25 in summary:
            print(f"  - {city:<11} | {total_jam} jam | Suhu: {avg_suhu} C | PM2.5: {avg_pm25}")
    finally:
        con.close()
        if tmp_path.exists():
            tmp_path.unlink()

    return parquet_path


def main() -> None:
    now_wib = datetime.now(WIB)
    target_date = (now_wib - timedelta(days=1)).strftime("%Y-%m-%d")
    ingested_at = now_wib.strftime("%Y-%m-%dT%H:%M:%S")

    weather_raw = {}
    aq_raw = {}

    for city, coord in CITIES.items():
        print(f"Mengambil data {city} untuk {target_date}...")
        weather_raw[city] = fetch_json(
            WEATHER_URL,
            coord["lat"],
            coord["lon"],
            "temperature_2m,relative_humidity_2m,precipitation",
            target_date,
        )
        aq_raw[city] = fetch_json(
            AQ_URL,
            coord["lat"],
            coord["lon"],
            "pm10,pm2_5",
            target_date,
        )

    save_bronze(BRONZE_WEATHER_DIR, target_date, weather_raw)
    save_bronze(BRONZE_AQ_DIR, target_date, aq_raw)

    rows = build_silver_rows(weather_raw, aq_raw, target_date, ingested_at)
    write_silver_parquet(rows, target_date)
    print("\nSelesai! Layer Bronze (JSON) dan Silver (Parquet) berhasil dibuat.")


if __name__ == "__main__":
    main()