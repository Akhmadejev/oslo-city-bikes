-- Clean layer: one row per valid trip, with proper types and Oslo local time.
-- Rows that break the operator's own rules (under one minute, end before
-- start, missing station) are left out. The data checks report how many.
CREATE OR REPLACE TABLE trips AS
WITH typed AS (
    SELECT DISTINCT
        TRY_CAST(started_at AS TIMESTAMPTZ) AS started_at_utc,
        TRY_CAST(ended_at AS TIMESTAMPTZ)   AS ended_at_utc,
        TRY_CAST(duration AS INTEGER)       AS duration_s,
        NULLIF(TRIM(start_station_id), '')  AS start_station_id,
        NULLIF(TRIM(end_station_id), '')    AS end_station_id,
        source_month
    FROM raw_trips
),
valid AS (
    SELECT
        *,
        timezone('Europe/Oslo', started_at_utc) AS started_at,
        timezone('Europe/Oslo', ended_at_utc)   AS ended_at
    FROM typed
    WHERE started_at_utc IS NOT NULL
      AND ended_at_utc IS NOT NULL
      AND ended_at_utc > started_at_utc
      AND duration_s >= 60
      AND start_station_id IS NOT NULL
      AND end_station_id IS NOT NULL
)
SELECT
    started_at,
    ended_at,
    CAST(started_at AS DATE)        AS trip_date,
    hour(started_at)                AS start_hour,
    hour(ended_at)                  AS end_hour,
    isodow(started_at)              AS weekday,      -- 1 = Monday, 7 = Sunday
    -- A working day is Monday to Friday, except public holidays.
    isodow(started_at) <= 5
        AND CAST(started_at AS DATE) NOT IN (SELECT holiday_date FROM holidays)
                                    AS is_workday,
    duration_s,
    start_station_id,
    end_station_id,
    source_month
FROM valid;
