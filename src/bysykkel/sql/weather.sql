-- Hourly weather for Oslo in Oslo local time. Empty until the weather has been fetched.
-- The temperature is measured at the time given, and the precipitation is what
-- fell during the hour that ended at that time.
CREATE TABLE IF NOT EXISTS weather (
    measured_at      TIMESTAMP,
    temperature_c    DOUBLE,
    precipitation_mm DOUBLE
);
