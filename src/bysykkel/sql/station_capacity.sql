-- How many bikes each station has room for. Empty until it has been fetched.
-- This is the capacity on the day it was fetched, not a history of it.
CREATE TABLE IF NOT EXISTS station_capacity (
    station_id VARCHAR,
    name       VARCHAR,
    capacity   INTEGER
);
