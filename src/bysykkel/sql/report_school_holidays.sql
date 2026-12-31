-- School holidays that overlap the period.
SELECT
    greatest(first_day, (SELECT min(trip_date) FROM trips)) AS first_day,
    least(last_day, (SELECT max(trip_date) FROM trips))     AS last_day,
    name
FROM school_holidays
WHERE last_day >= (SELECT min(trip_date) FROM trips)
  AND first_day <= (SELECT max(trip_date) FROM trips)
ORDER BY first_day;
