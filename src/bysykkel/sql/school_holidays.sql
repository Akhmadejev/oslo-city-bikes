-- School holidays in Oslo, first and last day included. The rows come from
-- calendar/oslo_school_holidays.csv and are inserted when the clean tables are built.
CREATE OR REPLACE TABLE school_holidays (
    first_day DATE,
    last_day  DATE,
    name      VARCHAR
);
