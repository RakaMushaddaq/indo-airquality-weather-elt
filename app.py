from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
GOLD_DIR = BASE_DIR / "data" / "gold"
DAILY_PARQUET = GOLD_DIR / "mart_daily_city.parquet"
HOURLY_PARQUET = GOLD_DIR / "mart_hourly_pattern.parquet"

st.set_page_config(
    page_title="Indo Air Quality & Weather Dashboard",
    page_icon="🌫️",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def load_parquet(path_str: str, mtime: float) -> pd.DataFrame:
    # mtime dipakai agar cache otomatis refresh saat file Parquet berubah
    del mtime
    con = duckdb.connect()
    try:
        return con.sql(f"SELECT * FROM read_parquet('{path_str}')").df()
    finally:
        con.close()


def main() -> None:
    st.title("Indo Air Quality & Weather Dashboard")
    st.caption(
        "Data otomatis diperbarui harian via GitHub Actions "
        "(Open-Meteo API → Bronze JSON → Silver Parquet → DuckDB SQL Gold Marts)."
    )

    if not DAILY_PARQUET.exists() or not HOURLY_PARQUET.exists():
        st.error(
            "File Parquet Gold belum ditemukan. Jalankan `python src/transform.py` terlebih dahulu."
        )
        st.stop()

    daily_df = load_parquet(DAILY_PARQUET.as_posix(), DAILY_PARQUET.stat().st_mtime)
    hourly_df = load_parquet(HOURLY_PARQUET.as_posix(), HOURLY_PARQUET.stat().st_mtime)

    daily_df["date"] = pd.to_datetime(daily_df["date"]).dt.date

    # Sidebar filter
    st.sidebar.header("Filter Data")
    all_cities = sorted(daily_df["city"].unique().tolist())
    selected_cities = st.sidebar.multiselect(
        "Pilih Kota",
        options=all_cities,
        default=all_cities,
    )

    if not selected_cities:
        st.warning("Pilih minimal satu kota di sidebar untuk menampilkan visualisasi.")
        st.stop()

    min_date = daily_df["date"].min()
    max_date = daily_df["date"].max()

    if min_date == max_date:
        start_date = end_date = max_date
        st.sidebar.info(f"Data tersedia untuk tanggal: {max_date}")
    else:
        date_range = st.sidebar.date_input(
            "Rentang Tanggal",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date,
        )
        if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
            start_date, end_date = date_range
        elif isinstance(date_range, (tuple, list)) and len(date_range) == 1:
            start_date = end_date = date_range[0]
        else:
            start_date = end_date = date_range

    filtered_daily = daily_df[
        (daily_df["city"].isin(selected_cities))
        & (daily_df["date"] >= start_date)
        & (daily_df["date"] <= end_date)
    ].copy()
    filtered_hourly = hourly_df[hourly_df["city"].isin(selected_cities)].copy()

    if filtered_daily.empty:
        st.info("Tidak ada data untuk kombinasi filter yang dipilih.")
        st.stop()

    latest_date = filtered_daily["date"].max()
    latest_df = filtered_daily[filtered_daily["date"] == latest_date].sort_values(
        "avg_pm2_5", ascending=False
    )
    prev_dates = sorted([d for d in filtered_daily["date"].unique() if d < latest_date])
    prev_df = (
        filtered_daily[filtered_daily["date"] == prev_dates[-1]]
        if prev_dates
        else pd.DataFrame()
    )

    # Hitung metrik ringkasan tanggal terbaru
    avg_pm25 = latest_df["avg_pm2_5"].mean()
    avg_temp = latest_df["avg_temp_c"].mean()

    delta_pm25 = None
    if not prev_df.empty and pd.notna(avg_pm25):
        prev_pm25 = prev_df["avg_pm2_5"].mean()
        if pd.notna(prev_pm25):
            delta_pm25 = f"{avg_pm25 - prev_pm25:+.2f} µg/m³ vs {prev_dates[-1]}"

    delta_temp = None
    if not prev_df.empty and pd.notna(avg_temp):
        prev_temp = prev_df["avg_temp_c"].mean()
        if pd.notna(prev_temp):
            delta_temp = f"{avg_temp - prev_temp:+.2f} °C vs {prev_dates[-1]}"

    valid_pm25 = latest_df.dropna(subset=["avg_pm2_5"])
    if not valid_pm25.empty:
        worst_row = valid_pm25.iloc[0]
        worst_city = worst_row["city"]
        worst_val = f"{worst_row['avg_pm2_5']:.1f} µg/m³"
    else:
        worst_city = "-"
        worst_val = "N/A"

    st.subheader(f"Ringkasan Tanggal Terbaru: {latest_date}")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric(
        "Rata-rata PM2.5",
        f"{avg_pm25:.2f} µg/m³" if pd.notna(avg_pm25) else "N/A",
        delta=delta_pm25,
        delta_color="inverse",
        border=True,
    )
    col2.metric(
        "Kota PM2.5 Tertinggi",
        worst_city,
        delta=worst_val,
        delta_color="off",
        border=True,
    )
    col3.metric(
        "Rata-rata Suhu",
        f"{avg_temp:.2f} °C" if pd.notna(avg_temp) else "N/A",
        delta=delta_temp,
        border=True,
    )
    col4.metric(
        "Total Hari Data",
        f"{filtered_daily['date'].nunique()} hari",
        delta=f"{len(selected_cities)} kota dipilih",
        delta_color="off",
        border=True,
    )

    tab_aq, tab_weather, tab_data = st.tabs(
        ["Kualitas Udara (PM2.5)", "Cuaca & Suhu", "Tabel Data Gold"]
    )

    with tab_aq:
        c_left, c_right = st.columns(2)
        with c_left:
            st.markdown(f"**Peringkat PM2.5 Rata-rata ({latest_date})**")
            st.bar_chart(
                latest_df,
                x="city",
                y="avg_pm2_5",
                x_label="Kota",
                y_label="PM2.5 (µg/m³)",
                color="#ff6b6b",
                sort=False,
                width="stretch",
            )
        with c_right:
            st.markdown("**Pola Rata-rata PM2.5 per Jam (WIB)**")
            st.line_chart(
                filtered_hourly,
                x="hour_wib",
                y="avg_pm2_5",
                color="city",
                x_label="Jam (WIB)",
                y_label="PM2.5 (µg/m³)",
                width="stretch",
            )

        st.markdown("**Tren Harian PM2.5 per Kota**")
        if filtered_daily["date"].nunique() >= 2:
            st.line_chart(
                filtered_daily,
                x="date",
                y="avg_pm2_5",
                color="city",
                x_label="Tanggal",
                y_label="Rata-rata PM2.5 (µg/m³)",
                width="stretch",
            )
        else:
            st.info("Pilih rentang minimal 2 hari untuk melihat grafik tren harian.")

    with tab_weather:
        w_left, w_right = st.columns(2)
        with w_left:
            st.markdown(f"**Rata-rata Suhu ({latest_date})**")
            temp_sorted = latest_df.sort_values("avg_temp_c", ascending=False)
            st.bar_chart(
                temp_sorted,
                x="city",
                y="avg_temp_c",
                x_label="Kota",
                y_label="Suhu (°C)",
                color="#f59e0b",
                sort=False,
                width="stretch",
            )
        with w_right:
            st.markdown(f"**Total Curah Hujan ({latest_date})**")
            rain_sorted = latest_df.sort_values("total_precipitation_mm", ascending=False)
            st.bar_chart(
                rain_sorted,
                x="city",
                y="total_precipitation_mm",
                x_label="Kota",
                y_label="Curah Hujan (mm)",
                color="#38bdf8",
                sort=False,
                width="stretch",
            )

        st.markdown("**Pola Rata-rata Suhu per Jam (WIB)**")
        st.line_chart(
            filtered_hourly,
            x="hour_wib",
            y="avg_temp_c",
            color="city",
            x_label="Jam (WIB)",
            y_label="Suhu (°C)",
            width="stretch",
        )

    with tab_data:
        st.markdown("**Gold Mart: `mart_daily_city`**")
        st.dataframe(
            filtered_daily.sort_values(
                ["date", "pollution_rank_daily", "city"],
                ascending=[False, True, True],
            ),
            hide_index=True,
            width="stretch",
        )
        csv_bytes = filtered_daily.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Download Data Harian (CSV)",
            data=csv_bytes,
            file_name="indo_airquality_weather_daily.csv",
            mime="text/csv",
        )

        st.markdown("**Gold Mart: `mart_hourly_pattern`**")
        st.dataframe(
            filtered_hourly.sort_values(["city", "hour_wib"]),
            hide_index=True,
            width="stretch",
        )

    with st.expander("Catatan Kualitas Data & Arsitektur"):
        st.markdown(
            "- **Pipeline:** Data ditarik otomatis tiap pukul 07:15 WIB oleh GitHub Actions "
            "dari API publik Open-Meteo, lalu divalidasi dengan 16 *hard check* sebelum commit.\n"
            "- **Keterbatasan Sumber:** Kota yang berdekatan (seperti Magelang & Yogyakarta) "
            "dapat menunjukkan nilai PM2.5 yang identik karena resolusi grid model kualitas udara "
            "Open-Meteo lebih lebar dibanding model cuaca."
        )


if __name__ == "__main__":
    main()