-- How many trips leave and reach every station in each quarter of an hour of an
-- ordinary working day, added up over the season. The quarters are counted from
-- 05:00, when the night is at its quietest, and a trip that ends after midnight
-- is counted in the last quarter.
-- The parameters are the first minute of the day, the minutes in a step and the last step.
WITH working AS (
    SELECT day FROM days WHERE day_type = 'ordinary working day'
),
moves AS (
    SELECT start_station_id AS station_id,
           (hour(started_at) * 60 + minute(started_at) - $1) // $2 AS step,
           1 AS departures,
           0 AS arrivals
    FROM trips
    WHERE trip_date IN (SELECT day FROM working)
      AND hour(started_at) * 60 + minute(started_at) >= $1
    UNION ALL
    SELECT end_station_id,
           CASE WHEN CAST(ended_at AS DATE) = trip_date
                THEN least((hour(ended_at) * 60 + minute(ended_at) - $1) // $2, $3)
                ELSE $3 END,
           0,
           1
    FROM trips
    WHERE trip_date IN (SELECT day FROM working)
      AND hour(started_at) * 60 + minute(started_at) >= $1
)
SELECT station_id, step, sum(departures) AS departures, sum(arrivals) AS arrivals
FROM moves
GROUP BY 1, 2
ORDER BY 1, 2;
