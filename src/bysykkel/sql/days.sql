-- One row per day in the period, with the kind of day it was and the weather.
-- The morning rush looks different in the summer holiday and on a wet morning,
-- so the report needs to know which days are which.
CREATE OR REPLACE TABLE days AS
WITH span AS (
    SELECT min(trip_date) AS first_day, max(trip_date) AS last_day FROM trips
),
calendar AS (
    SELECT CAST(unnest(generate_series(first_day, last_day, INTERVAL 1 DAY)) AS DATE) AS day
    FROM span
    WHERE first_day IS NOT NULL
),
flagged AS (
    SELECT
        c.day,
        isodow(c.day)                               AS weekday,       -- 1 = Monday, 7 = Sunday
        h.name                                      AS public_holiday,
        s.name                                      AS school_holiday,
        -- The same rule as in the trips table.
        isodow(c.day) <= 5 AND h.name IS NULL       AS is_workday
    FROM calendar AS c
    LEFT JOIN holidays AS h ON h.holiday_date = c.day
    LEFT JOIN school_holidays AS s ON c.day BETWEEN s.first_day AND s.last_day
),
neighbours AS (
    SELECT
        *,
        lag(is_workday)  OVER (ORDER BY day) AS workday_before,
        lead(is_workday) OVER (ORDER BY day) AS workday_after
    FROM flagged
),
-- Rain belongs to the hour it fell in, which is the hour before the time it is stored at.
-- Rain at night does not keep anyone from cycling, so only the hours from 06 to 22 count.
rain AS (
    SELECT
        CAST(measured_at - INTERVAL 1 HOUR AS DATE) AS day,
        round(sum(precipitation_mm), 1)             AS daytime_rain_mm
    FROM weather
    WHERE hour(measured_at - INTERVAL 1 HOUR) BETWEEN 6 AND 21
    GROUP BY 1
),
temperature AS (
    SELECT
        CAST(measured_at AS DATE)              AS day,
        round(avg(temperature_c), 1)  AS daytime_temperature_c
    FROM weather
    WHERE hour(measured_at) BETWEEN 7 AND 19
    GROUP BY 1
)
SELECT
    n.day,
    n.weekday,
    n.public_holiday,
    n.school_holiday,
    n.is_workday,
    CASE
        WHEN NOT n.is_workday THEN 'day off'
        -- A working day with a day off on both sides, like the Friday after Ascension Day.
        WHEN NOT coalesce(n.workday_before, true) AND NOT coalesce(n.workday_after, true)
            THEN 'squeezed day'
        WHEN n.school_holiday IS NOT NULL THEN 'school holiday'
        ELSE 'ordinary working day'
    END                                             AS day_type,
    r.daytime_rain_mm,
    t.daytime_temperature_c
FROM neighbours AS n
LEFT JOIN rain AS r USING (day)
LEFT JOIN temperature AS t USING (day)
ORDER BY n.day;
