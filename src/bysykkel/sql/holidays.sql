-- Norwegian public holidays for the years in the data. The rows are worked out
-- in holidays.py and inserted when the clean tables are built.
CREATE OR REPLACE TABLE holidays (
    holiday_date DATE,
    name         VARCHAR
);
