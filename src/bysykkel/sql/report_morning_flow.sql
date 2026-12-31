-- Which stations lose bikes in the morning rush (07:00 to 08:59 on working days),
-- and which fill up?
-- Net outflow = bikes leaving minus bikes arriving, averaged per working day.
-- A high positive number means the station drains and needs bikes delivered.
-- A high negative number means it fills up, and there may be nowhere to park.
-- Weekends and public holidays are left out, since they have no rush hour.
WITH working_days AS (
    SELECT DISTINCT trip_date AS day FROM trips WHERE is_workday
),
departures AS (
    SELECT trip_date AS day, start_station_id AS station_id, count(*) AS n
    FROM trips
    WHERE is_workday AND start_hour IN (7, 8)
    GROUP BY 1, 2
),
arrivals AS (
    SELECT trip_date AS day, end_station_id AS station_id, count(*) AS n
    FROM trips
    WHERE is_workday AND end_hour IN (7, 8)
    GROUP BY 1, 2
),
-- One row per station and working day, also for the days when nothing happened there.
station_days AS (
    SELECT
        s.station_id,
        coalesce(d.n, 0) AS departures,
        coalesce(a.n, 0) AS arrivals
    FROM stations AS s
    CROSS JOIN working_days AS w
    LEFT JOIN departures AS d ON d.station_id = s.station_id AND d.day = w.day
    LEFT JOIN arrivals AS a ON a.station_id = s.station_id AND a.day = w.day
),
per_station AS (
    SELECT
        station_id,
        sum(departures)                            AS departures,
        sum(arrivals)                              AS arrivals,
        count(*)                                   AS days,
        -- On one morning in ten the station gains more bikes than this.
        quantile_cont(departures - arrivals, 0.1)  AS net_outflow_low
    FROM station_days
    GROUP BY 1
)
SELECT
    s.station_id,
    s.name,
    s.latitude,
    s.longitude,
    c.capacity,
    round(p.departures / p.days, 1)                 AS departures_per_day,
    round(p.arrivals / p.days, 1)                   AS arrivals_per_day,
    round((p.departures - p.arrivals) / p.days, 1)  AS net_outflow_per_day,
    round(p.net_outflow_low, 0)                     AS net_outflow_low
FROM per_station AS p
JOIN stations AS s USING (station_id)
LEFT JOIN station_capacity AS c USING (station_id)
WHERE p.departures + p.arrivals > 0
ORDER BY net_outflow_per_day DESC, s.name
LIMIT ?;
