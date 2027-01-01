-- Every trip of the ordinary working days, in the order they started, for playing
-- the days through. The days and the stations are numbered from 0, the stations in
-- the same order as the planner reads them, and the time is in steps from the first
-- minute of the day. A trip that ends after midnight is put in the last step.
-- The parameters are the first minute of the day, the minutes in a step and the last step.
WITH numbered AS (
    SELECT station_id, row_number() OVER (ORDER BY name, station_id) - 1 AS position
    FROM stations
),
working AS (
    SELECT day, row_number() OVER (ORDER BY day) - 1 AS number
    FROM days
    WHERE day_type = 'ordinary working day'
)
SELECT
    w.number                                                       AS day,
    (hour(t.started_at) * 60 + minute(t.started_at) - $1) // $2    AS start_step,
    o.position                                                     AS origin,
    CASE WHEN CAST(t.ended_at AS DATE) = t.trip_date
         THEN least((hour(t.ended_at) * 60 + minute(t.ended_at) - $1) // $2, $3)
         ELSE $3 END                                               AS end_step,
    d.position                                                     AS destination
FROM trips AS t
JOIN working AS w ON w.day = t.trip_date
JOIN numbered AS o ON o.station_id = t.start_station_id
JOIN numbered AS d ON d.station_id = t.end_station_id
WHERE hour(t.started_at) * 60 + minute(t.started_at) >= $1
ORDER BY w.number, t.started_at, t.ended_at, o.position, d.position;
