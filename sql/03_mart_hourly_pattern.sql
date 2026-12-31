CREATE OR REPLACE TABLE mart_hourly_pattern AS
SELECT
    city,
    hour_wib,
    time_of_day,
    COUNT(*) AS sample_days,
    ROUND(AVG(temperature_c), 2) AS avg_temp_c,
    ROUND(AVG(humidity_pct), 2) AS avg_humidity_pct,
    ROUND(AVG(pm2_5), 2) AS avg_pm2_5,
    ROUND(AVG(pm10), 2) AS avg_pm10
FROM stg_weather_aq
GROUP BY city, hour_wib, time_of_day
ORDER BY city ASC, hour_wib ASC;