CREATE OR REPLACE TABLE mart_daily_city AS
WITH daily_agg AS (
    SELECT
        date,
        city,
        COUNT(*) AS recorded_hours,
        ROUND(AVG(temperature_c), 2) AS avg_temp_c,
        ROUND(MIN(temperature_c), 2) AS min_temp_c,
        ROUND(MAX(temperature_c), 2) AS max_temp_c,
        ROUND(AVG(humidity_pct), 2) AS avg_humidity_pct,
        ROUND(SUM(precipitation_mm), 2) AS total_precipitation_mm,
        SUM(CASE WHEN is_rainy_hour THEN 1 ELSE 0 END) AS rainy_hours,
        ROUND(AVG(pm2_5), 2) AS avg_pm2_5,
        ROUND(MAX(pm2_5), 2) AS max_pm2_5,
        ROUND(AVG(pm10), 2) AS avg_pm10
    FROM stg_weather_aq
    GROUP BY date, city
)
SELECT
    date,
    city,
    recorded_hours,
    avg_temp_c,
    min_temp_c,
    max_temp_c,
    avg_humidity_pct,
    total_precipitation_mm,
    rainy_hours,
    avg_pm2_5,
    max_pm2_5,
    avg_pm10,
    CASE
        WHEN avg_pm2_5 IS NULL THEN 'Unknown'
        WHEN avg_pm2_5 <= 15.5 THEN 'Good'
        WHEN avg_pm2_5 <= 55.4 THEN 'Moderate'
        WHEN avg_pm2_5 <= 150.4 THEN 'Unhealthy'
        ELSE 'Very Unhealthy'
    END AS daily_aq_category,
    RANK() OVER (
        PARTITION BY date
        ORDER BY avg_pm2_5 DESC NULLS LAST
    ) AS pollution_rank_daily,
    ROUND(
        AVG(avg_pm2_5) OVER (
            PARTITION BY city
            ORDER BY date
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ),
        2
    ) AS pm2_5_rolling_7d_avg
FROM daily_agg
ORDER BY date DESC, pollution_rank_daily ASC, city ASC;