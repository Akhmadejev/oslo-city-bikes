-- How long it takes to drive between every two stations, and how far it is by road.
-- The times are without traffic. The parameter is the path of the CSV file.
CREATE OR REPLACE TABLE drive_times AS
SELECT
    CAST(from_station_id AS VARCHAR) AS from_station_id,
    CAST(to_station_id AS VARCHAR)   AS to_station_id,
    CAST(minutes AS DOUBLE)          AS minutes,
    CAST(kilometres AS DOUBLE)       AS kilometres
FROM read_csv($1, header = true, all_varchar = true);
