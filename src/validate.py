from pathlib import Path
import sys

import duckdb

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "gold" / "warehouse.duckdb"

# Aturan: 0 baris bermasalah = PASS, lebih dari 0 = FAIL
HARD_CHECKS = [
    (
        "stg_not_null_keys",
        """
        SELECT COUNT(*) FROM stg_weather_aq
        WHERE city IS NULL OR observed_at IS NULL OR date IS NULL
        """,
    ),
    (
        "stg_unique_city_observed_at",
        """
        SELECT COUNT(*) FROM (
            SELECT city, observed_at
            FROM stg_weather_aq
            GROUP BY city, observed_at
            HAVING COUNT(*) > 1
        )
        """,
    ),
    (
        "stg_valid_aq_status",
        """
        SELECT COUNT(*) FROM stg_weather_aq
        WHERE air_quality_status NOT IN (
            'Unknown', 'Good', 'Moderate', 'Unhealthy', 'Very Unhealthy'
        )
        """,
    ),
    (
        "stg_temperature_range_indonesia",
        """
        SELECT COUNT(*) FROM stg_weather_aq
        WHERE temperature_c IS NOT NULL AND (temperature_c < -5 OR temperature_c > 50)
        """,
    ),
    (
        "stg_humidity_range_0_100",
        """
        SELECT COUNT(*) FROM stg_weather_aq
        WHERE humidity_pct IS NOT NULL AND (humidity_pct < 0 OR humidity_pct > 100)
        """,
    ),
    (
        "stg_non_negative_precipitation",
        """
        SELECT COUNT(*) FROM stg_weather_aq
        WHERE precipitation_mm IS NOT NULL AND precipitation_mm < 0
        """,
    ),
    (
        "stg_pm25_reasonable_range",
        """
        SELECT COUNT(*) FROM stg_weather_aq
        WHERE pm2_5 IS NOT NULL AND (pm2_5 < 0 OR pm2_5 > 1000)
        """,
    ),
    (
        "stg_pm10_reasonable_range",
        """
        SELECT COUNT(*) FROM stg_weather_aq
        WHERE pm10 IS NOT NULL AND (pm10 < 0 OR pm10 > 1500)
        """,
    ),
    (
        "mart_daily_not_null_keys",
        """
        SELECT COUNT(*) FROM mart_daily_city
        WHERE date IS NULL OR city IS NULL OR recorded_hours IS NULL
        """,
    ),
    (
        "mart_daily_unique_date_city",
        """
        SELECT COUNT(*) FROM (
            SELECT date, city
            FROM mart_daily_city
            GROUP BY date, city
            HAVING COUNT(*) > 1
        )
        """,
    ),
    (
        "mart_daily_accepted_cities",
        """
        SELECT COUNT(*) FROM mart_daily_city
        WHERE city NOT IN ('Magelang', 'Yogyakarta', 'Semarang', 'Jakarta', 'Surabaya')
        """,
    ),
    (
        "mart_daily_complete_24_hours",
        """
        SELECT COUNT(*) FROM mart_daily_city
        WHERE recorded_hours != 24
        """,
    ),
    (
        "mart_hourly_unique_city_hour",
        """
        SELECT COUNT(*) FROM (
            SELECT city, hour_wib
            FROM mart_hourly_pattern
            GROUP BY city, hour_wib
            HAVING COUNT(*) > 1
        )
        """,
    ),
]

NON_EMPTY_TABLES = [
    "stg_weather_aq",
    "mart_daily_city",
    "mart_hourly_pattern",
]


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database {DB_PATH} tidak ditemukan. Jalankan src/transform.py dulu."
        )

    con = duckdb.connect(str(DB_PATH), read_only=True)
    failed = []
    total_checks = len(NON_EMPTY_TABLES) + len(HARD_CHECKS)

    try:
        print("Menjalankan Data Quality Checks...\n")

        for table in NON_EMPTY_TABLES:
            count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            if count > 0:
                print(f"  [PASS] {table}_not_empty ({count} baris)")
            else:
                print(f"  [FAIL] {table}_not_empty (0 baris)")
                failed.append(f"{table}_not_empty")

        for name, query in HARD_CHECKS:
            bad_rows = con.execute(query).fetchone()[0]
            if bad_rows == 0:
                print(f"  [PASS] {name} (0 baris bermasalah)")
            else:
                print(f"  [FAIL] {name} ({bad_rows} baris bermasalah)")
                failed.append(name)

        # Peringatan non-blocking: deteksi kota berbeda dengan rata-rata PM2.5 identik
        shared_pm25 = con.execute(
            """
            SELECT date, avg_pm2_5, STRING_AGG(city, ', ' ORDER BY city) AS cities
            FROM mart_daily_city
            WHERE avg_pm2_5 IS NOT NULL
            GROUP BY date, avg_pm2_5
            HAVING COUNT(*) > 1
            ORDER BY date DESC
            """
        ).fetchall()

        if shared_pm25:
            print("\nPeringatan Observability (tidak menggagalkan pipeline):")
            for date_val, pm25_val, cities in shared_pm25:
                print(
                    f"  [WARN] {date_val}: avg_pm2_5 identik ({pm25_val}) pada [{cities}] "
                    "(kemungkinan resolusi grid model Open-Meteo)."
                )
    finally:
        con.close()

    if failed:
        print(
            f"\nValidasi GAGAL: {len(failed)}/{total_checks} check tidak lolos -> "
            f"{', '.join(failed)}"
        )
        sys.exit(1)

    print(f"\nSemua hard check LOLOS ({total_checks}/{total_checks}). Layer Gold siap dipakai!")


if __name__ == "__main__":
    main()