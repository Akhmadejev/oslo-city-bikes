-- Average number of trips started per hour of the day, for each kind of day.
-- The one squeezed day is left out, since one day is not an average of anything.
WITH kinds AS (
    SELECT day_type, count(*) AS n
    FROM days
    WHERE day IN (SELECT trip_date FROM trips)
    GROUP BY 1
)
SELECT
    d.day_type,
    t.start_hour,
    round(count(*) / any_value(k.n), 1) AS trips_per_day
FROM trips AS t
JOIN days AS d ON d.day = t.trip_date
JOIN kinds AS k USING (day_type)
WHERE d.day_type <> 'squeezed day'
GROUP BY 1, 2
ORDER BY 1, 2;
