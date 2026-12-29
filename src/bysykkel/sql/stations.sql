-- Station dimension, built from both ends of every trip.
-- A station that was renamed or moved keeps its most recent name and position.
CREATE OR REPLACE TABLE stations AS
WITH seen AS (
    SELECT
        NULLIF(TRIM(start_station_id), '')           AS station_id,
        start_station_name                           AS name,
        TRY_CAST(start_station_latitude AS DOUBLE)   AS latitude,
        TRY_CAST(start_station_longitude AS DOUBLE)  AS longitude,
        TRY_CAST(started_at AS TIMESTAMPTZ)          AS seen_at
    FROM raw_trips
    UNION ALL
    SELECT
        NULLIF(TRIM(end_station_id), ''),
        end_station_name,
        TRY_CAST(end_station_latitude AS DOUBLE),
        TRY_CAST(end_station_longitude AS DOUBLE),
        TRY_CAST(ended_at AS TIMESTAMPTZ)
    FROM raw_trips
)
SELECT
    station_id,
    arg_max(name, seen_at)      AS name,
    arg_max(latitude, seen_at)  AS latitude,
    arg_max(longitude, seen_at) AS longitude
FROM seen
WHERE station_id IS NOT NULL
  AND seen_at IS NOT NULL
GROUP BY station_id;
