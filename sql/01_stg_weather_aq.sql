CREATE OR REPLACE VIEW stg_weather_aq AS
WITH deduplicated AS (
    SELECT
        city,
        observed_at,
        date,
        EXTRACT(HOUR FROM observed_at)::INTEGER AS hour_wib,
        temperature_c,
        humidity_pct,
        precipitation_mm,
        pm2_5,
        pm10,
        ingested_at_wib,
        ROW_NUMBER() OVER (
            PARTITION BY city, observed_at
            ORDER BY ingested_at_wib DESC
        ) AS rn
    FROM raw_silver
)
SELECT
    city,
    observed_at,
    date,
    hour_wib,
    CASE
        WHEN hour_wib BETWEEN 5 AND 10 THEN 'Pagi'
        WHEN hour_wib BETWEEN 11 AND 14 THEN 'Siang'
        WHEN hour_wib BETWEEN 15 AND 17 THEN 'Sore'
        ELSE 'Malam'
    END AS time_of_day,
    temperature_c,
    humidity_pct,
    precipitation_mm,
    pm2_5,
    pm10,
    CASE
        WHEN pm2_5 IS NULL THEN 'Unknown'
        WHEN pm2_5 <= 15.5 THEN 'Good'
        WHEN pm2_5 <= 55.4 THEN 'Moderate'
        WHEN pm2_5 <= 150.4 THEN 'Unhealthy'
        ELSE 'Very Unhealthy'
    END AS air_quality_status,
    CASE
        WHEN precipitation_mm IS NULL THEN NULL
        ELSE precipitation_mm > 0.0
    END AS is_rainy_hour,
    ingested_at_wib
FROM deduplicated
WHERE rn = 1;