CREATE TABLE dim_municipality (
    municipality_code TEXT PRIMARY KEY NOT NULL,
    municipality_name TEXT NOT NULL,
    state_code TEXT NOT NULL CHECK (state_code GLOB '[A-Z][A-Z]')
) STRICT;

CREATE TABLE fact_municipality_year (
    municipality_code TEXT NOT NULL REFERENCES dim_municipality,
    reference_year INTEGER NOT NULL CHECK (reference_year BETWEEN 2016 AND 2018),
    reference_date TEXT GENERATED ALWAYS AS (printf('%04d-01-01', reference_year))
        STORED REFERENCES dim_date,
    gdp_thousand_brl INTEGER NOT NULL CHECK (gdp_thousand_brl > 0),
    population INTEGER NOT NULL CHECK (population > 0),
    PRIMARY KEY (municipality_code, reference_year)
) STRICT;

ALTER TABLE dim_customer ADD COLUMN municipality_code TEXT REFERENCES dim_municipality;
ALTER TABLE dim_seller ADD COLUMN municipality_code TEXT REFERENCES dim_municipality;
ALTER TABLE dim_date ADD COLUMN is_national_holiday INTEGER CHECK (is_national_holiday IN (0, 1));
ALTER TABLE dim_date ADD COLUMN national_holiday_name TEXT;

CREATE INDEX dim_customer_municipality ON dim_customer (municipality_code);
CREATE INDEX dim_seller_municipality ON dim_seller (municipality_code);
CREATE INDEX fact_municipality_year_reference ON fact_municipality_year (reference_year);
