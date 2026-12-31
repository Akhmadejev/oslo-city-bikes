-- Public holidays in the period that fall on Monday to Friday.
-- These are the days that would otherwise have counted as working days.
SELECT h.holiday_date, h.name
FROM holidays AS h
WHERE isodow(h.holiday_date) <= 5
  AND h.holiday_date BETWEEN (SELECT min(trip_date) FROM trips)
                         AND (SELECT max(trip_date) FROM trips)
ORDER BY h.holiday_date;
