-- How much does rain cost in trips? Ordinary working days only, and a wet day is
-- compared with the dry days of the same month, so that a wet day in November
-- is not compared with a dry day in June.
-- A wet day has at least 1 mm of rain between 06:00 and 22:00.
WITH daily AS (
    SELECT
        d.day,
        month(d.day)             AS month,
        d.daytime_rain_mm >= 1   AS wet,
        count(t.trip_date)       AS trips
    FROM days AS d
    LEFT JOIN trips AS t ON t.trip_date = d.day
    WHERE d.day_type = 'ordinary working day'
      AND d.daytime_rain_mm IS NOT NULL
    GROUP BY ALL
),
by_month AS (
    SELECT
        month,
        count(*) FILTER (WHERE wet)        AS wet_days,
        count(*) FILTER (WHERE NOT wet)    AS dry_days,
        avg(trips) FILTER (WHERE wet)      AS wet_trips,
        avg(trips) FILTER (WHERE NOT wet)  AS dry_trips
    FROM daily
    GROUP BY 1
)
SELECT
    coalesce(sum(wet_days), 0)                                              AS wet_days,
    coalesce(sum(dry_days), 0)                                              AS dry_days,
    round(100 * sum(wet_days * (wet_trips / dry_trips - 1)) / sum(wet_days)) AS change_percent
FROM by_month
WHERE wet_days > 0 AND dry_days > 0;
