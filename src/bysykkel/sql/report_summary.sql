-- Key figures for the period in the database.
SELECT
    min(trip_date)                             AS first_day,
    max(trip_date)                             AS last_day,
    count(*)                                   AS trips,
    count(DISTINCT trip_date)                  AS days_with_trips,
    count(DISTINCT trip_date) FILTER (WHERE is_workday) AS working_days,
    (SELECT count(*) FROM stations)            AS stations,
    round(median(duration_s) / 60.0, 1)        AS median_minutes
FROM trips;
