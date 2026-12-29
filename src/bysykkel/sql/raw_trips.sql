-- Raw layer: the CSV files exactly as published, every column kept as text.
-- Nothing is cleaned here, so the data checks can see what was delivered.
CREATE TABLE IF NOT EXISTS raw_trips (
    started_at                VARCHAR,
    ended_at                  VARCHAR,
    duration                  VARCHAR,
    start_station_id          VARCHAR,
    start_station_name        VARCHAR,
    start_station_description VARCHAR,
    start_station_latitude    VARCHAR,
    start_station_longitude   VARCHAR,
    end_station_id            VARCHAR,
    end_station_name          VARCHAR,
    end_station_description   VARCHAR,
    end_station_latitude      VARCHAR,
    end_station_longitude     VARCHAR,
    source_month              VARCHAR
);
