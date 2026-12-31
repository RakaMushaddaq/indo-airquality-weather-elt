from pathlib import Path
import duckdb

BASE_DIR = Path(__file__).resolve().parent.parent
SILVER_DIR = BASE_DIR / "data" / "silver"
GOLD_DIR = BASE_DIR / "data" / "gold"
SQL_DIR = BASE_DIR / "sql"
DB_PATH = GOLD_DIR / "warehouse.duckdb"

SQL_FILES = [
    "01_stg_weather_aq.sql",
    "02_mart_daily_city.sql",
    "03_mart_hourly_pattern.sql",
]

GOLD_EXPORTS = [
    "mart_daily_city",
    "mart_hourly_pattern",
]


def main() -> None:
    silver_files = sorted(SILVER_DIR.glob("*.parquet"))
    if not silver_files:
        raise FileNotFoundError(
            f"Tidak ada file Parquet di {SILVER_DIR}. Jalankan src/extract.py dulu."
        )

    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    silver_glob = (SILVER_DIR / "*.parquet").as_posix()

    con = duckdb.connect(str(DB_PATH))
    try:
        # Expose seluruh file Silver sebagai view agar file .sql bebas path lokal
        con.execute(
            f"""
            CREATE OR REPLACE VIEW raw_silver AS
            SELECT * FROM read_parquet('{silver_glob}', union_by_name=true);
            """
        )

        for filename in SQL_FILES:
            sql_path = SQL_DIR / filename
            if not sql_path.exists():
                raise FileNotFoundError(f"File SQL tidak ditemukan: {sql_path}")
            sql_query = sql_path.read_text(encoding="utf-8")
            con.execute(sql_query)
            print(f"[OK] Executed {filename}")

        for table_name in GOLD_EXPORTS:
            out_path = (GOLD_DIR / f"{table_name}.parquet").as_posix()
            con.execute(f"COPY {table_name} TO '{out_path}' (FORMAT PARQUET);")
            row_count = con.execute(
                f"SELECT COUNT(*) FROM {table_name}"
            ).fetchone()[0]
            print(f"[OK] Exported {table_name}.parquet ({row_count} baris)")

        print("\nPreview mart_daily_city:")
        rows = con.execute(
            """
            SELECT date, pollution_rank_daily, city, avg_temp_c, avg_pm2_5, daily_aq_category
            FROM mart_daily_city
            ORDER BY date DESC, pollution_rank_daily ASC, city ASC
            LIMIT 10
            """
        ).fetchall()
        for date_val, rank, city, temp, pm25, cat in rows:
            print(
                f"  #{rank} | {date_val} | {city:<11} | Suhu: {temp:>5} C | PM2.5: {pm25:>5} | {cat}"
            )
    finally:
        con.close()

    print("\nSelesai! Layer Gold berhasil dibangun di data/gold/.")


if __name__ == "__main__":
    main()