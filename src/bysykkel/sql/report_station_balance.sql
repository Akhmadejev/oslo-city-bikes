-- How the number of bikes at one station changes through an average working day.
-- Every arrival adds a bike and every departure takes one, counted in steps of
-- ten minutes and added up from 05:00, when the night is at its quietest.
-- The parameter is the station.
WITH moves AS (
    SELECT hour(started_at) * 60 + minute(started_at) - minute(started_at) % 10 AS minute_of_day,
           -1 AS change
    FROM trips
    WHERE is_workday AND start_station_id = $1
    UNION ALL
    SELECT hour(ended_at) * 60 + minute(ended_at) - minute(ended_at) % 10,
           1
    FROM trips
    WHERE is_workday AND end_station_id = $1
),
steps AS (
    SELECT unnest(generate_series(300, 1430, 10)) AS minute_of_day
),
per_step AS (
    SELECT
        s.minute_of_day,
        coalesce(sum(m.change), 0)
            / (SELECT count(DISTINCT trip_date) FROM trips WHERE is_workday) AS change
    FROM steps AS s
    LEFT JOIN moves AS m USING (minute_of_day)
    GROUP BY 1
)
SELECT
    minute_of_day + 10                                   AS minute_of_day,
    round(sum(change) OVER (ORDER BY minute_of_day), 2)  AS change_in_bikes
FROM per_step
ORDER BY 1;
