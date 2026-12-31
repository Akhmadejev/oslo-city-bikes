-- One row per day in the period: the kind of day, the weather and the number of trips.
SELECT
    d.day,
    d.day_type,
    d.is_workday,
    d.school_holiday,
    d.daytime_rain_mm,
    d.daytime_temperature_c,
    count(t.trip_date)                                   AS trips,
    count(t.trip_date) FILTER (WHERE t.start_hour IN (7, 8)) AS morning_trips
FROM days AS d
LEFT JOIN trips AS t ON t.trip_date = d.day
GROUP BY ALL
ORDER BY d.day;
