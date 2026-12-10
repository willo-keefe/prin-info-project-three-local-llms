-- CS336 Project 1: HMDA import
-- State-generic for 2017 HMDA state CSVs downloaded with:
--   Records included: All records
--   Variable descriptions: Plain language labels and HMDA codes
--
-- Before running, place the chosen state CSV in the same directory as this
-- script and name it:
--   input.csv
--
-- Run in psql:
--   \i import.sql
--
-- The CSV must use the same 78-column 2017 HMDA schema and column order.
-- Preliminary must not already exist.
-- The source sequence_number field is replaced by generated sequential
-- primary-key values 1..N while the original row order is preserved.
--
-- Sources:
-- https://www.postgresql.org/docs/current/sql-copy.html
-- https://www.postgresql.org/docs/current/app-psql.html
-- https://www.postgresql.org/docs/current/datatype-numeric.html
-- https://files.consumerfinance.gov/hmda-historic-data-dictionaries/lar_record_format.pdf
-- https://files.consumerfinance.gov/hmda-historic-data-dictionaries/lar_record_codes.pdf

\set ON_ERROR_STOP on
\pset pager off

BEGIN;

CREATE TABLE Preliminary (
    as_of_year INTEGER,
    respondent_id TEXT,
    agency_name TEXT,
    agency_abbr TEXT,
    agency_code INTEGER,
    loan_type_name TEXT,
    loan_type INTEGER,
    property_type_name TEXT,
    property_type INTEGER,
    loan_purpose_name TEXT,
    loan_purpose INTEGER,
    owner_occupancy_name TEXT,
    owner_occupancy INTEGER,
    loan_amount_000s INTEGER,
    preapproval_name TEXT,
    preapproval INTEGER,
    action_taken_name TEXT,
    action_taken INTEGER,
    msamd_name TEXT,
    msamd INTEGER,
    state_name TEXT,
    state_abbr TEXT,
    state_code INTEGER,
    county_name TEXT,
    county_code INTEGER,
    census_tract_number TEXT,
    applicant_ethnicity_name TEXT,
    applicant_ethnicity INTEGER,
    co_applicant_ethnicity_name TEXT,
    co_applicant_ethnicity INTEGER,
    applicant_race_name_1 TEXT,
    applicant_race_1 INTEGER,
    applicant_race_name_2 TEXT,
    applicant_race_2 INTEGER,
    applicant_race_name_3 TEXT,
    applicant_race_3 INTEGER,
    applicant_race_name_4 TEXT,
    applicant_race_4 INTEGER,
    applicant_race_name_5 TEXT,
    applicant_race_5 INTEGER,
    co_applicant_race_name_1 TEXT,
    co_applicant_race_1 INTEGER,
    co_applicant_race_name_2 TEXT,
    co_applicant_race_2 INTEGER,
    co_applicant_race_name_3 TEXT,
    co_applicant_race_3 INTEGER,
    co_applicant_race_name_4 TEXT,
    co_applicant_race_4 INTEGER,
    co_applicant_race_name_5 TEXT,
    co_applicant_race_5 INTEGER,
    applicant_sex_name TEXT,
    applicant_sex INTEGER,
    co_applicant_sex_name TEXT,
    co_applicant_sex INTEGER,
    applicant_income_000s INTEGER,
    purchaser_type_name TEXT,
    purchaser_type INTEGER,
    denial_reason_name_1 TEXT,
    denial_reason_1 INTEGER,
    denial_reason_name_2 TEXT,
    denial_reason_2 INTEGER,
    denial_reason_name_3 TEXT,
    denial_reason_3 INTEGER,
    rate_spread NUMERIC,
    hoepa_status_name TEXT,
    hoepa_status INTEGER,
    lien_status_name TEXT,
    lien_status INTEGER,
    edit_status_name TEXT,
    edit_status INTEGER,
    sequence_number INTEGER PRIMARY KEY,
    population INTEGER,
    minority_population NUMERIC,
    hud_median_family_income INTEGER,
    tract_to_msamd_income NUMERIC,
    number_of_owner_occupied_units INTEGER,
    number_of_1_to_4_family_units INTEGER,
    application_date_indicator INTEGER
);

-- Load the source file into an all-TEXT temporary table first.
-- _import_order is temporary and is NOT an attribute of Preliminary.
CREATE TEMP TABLE hmda_import_stage (
    as_of_year TEXT,
    respondent_id TEXT,
    agency_name TEXT,
    agency_abbr TEXT,
    agency_code TEXT,
    loan_type_name TEXT,
    loan_type TEXT,
    property_type_name TEXT,
    property_type TEXT,
    loan_purpose_name TEXT,
    loan_purpose TEXT,
    owner_occupancy_name TEXT,
    owner_occupancy TEXT,
    loan_amount_000s TEXT,
    preapproval_name TEXT,
    preapproval TEXT,
    action_taken_name TEXT,
    action_taken TEXT,
    msamd_name TEXT,
    msamd TEXT,
    state_name TEXT,
    state_abbr TEXT,
    state_code TEXT,
    county_name TEXT,
    county_code TEXT,
    census_tract_number TEXT,
    applicant_ethnicity_name TEXT,
    applicant_ethnicity TEXT,
    co_applicant_ethnicity_name TEXT,
    co_applicant_ethnicity TEXT,
    applicant_race_name_1 TEXT,
    applicant_race_1 TEXT,
    applicant_race_name_2 TEXT,
    applicant_race_2 TEXT,
    applicant_race_name_3 TEXT,
    applicant_race_3 TEXT,
    applicant_race_name_4 TEXT,
    applicant_race_4 TEXT,
    applicant_race_name_5 TEXT,
    applicant_race_5 TEXT,
    co_applicant_race_name_1 TEXT,
    co_applicant_race_1 TEXT,
    co_applicant_race_name_2 TEXT,
    co_applicant_race_2 TEXT,
    co_applicant_race_name_3 TEXT,
    co_applicant_race_3 TEXT,
    co_applicant_race_name_4 TEXT,
    co_applicant_race_4 TEXT,
    co_applicant_race_name_5 TEXT,
    co_applicant_race_5 TEXT,
    applicant_sex_name TEXT,
    applicant_sex TEXT,
    co_applicant_sex_name TEXT,
    co_applicant_sex TEXT,
    applicant_income_000s TEXT,
    purchaser_type_name TEXT,
    purchaser_type TEXT,
    denial_reason_name_1 TEXT,
    denial_reason_1 TEXT,
    denial_reason_name_2 TEXT,
    denial_reason_2 TEXT,
    denial_reason_name_3 TEXT,
    denial_reason_3 TEXT,
    rate_spread TEXT,
    hoepa_status_name TEXT,
    hoepa_status TEXT,
    lien_status_name TEXT,
    lien_status TEXT,
    edit_status_name TEXT,
    edit_status TEXT,
    sequence_number TEXT,
    population TEXT,
    minority_population TEXT,
    hud_median_family_income TEXT,
    tract_to_msamd_income TEXT,
    number_of_owner_occupied_units TEXT,
    number_of_1_to_4_family_units TEXT,
    application_date_indicator TEXT,
    _import_order SERIAL PRIMARY KEY
) ON COMMIT DROP;

-- IMPORTANT: keep this entire \copy command on ONE physical line.
\copy hmda_import_stage (as_of_year, respondent_id, agency_name, agency_abbr, agency_code, loan_type_name, loan_type, property_type_name, property_type, loan_purpose_name, loan_purpose, owner_occupancy_name, owner_occupancy, loan_amount_000s, preapproval_name, preapproval, action_taken_name, action_taken, msamd_name, msamd, state_name, state_abbr, state_code, county_name, county_code, census_tract_number, applicant_ethnicity_name, applicant_ethnicity, co_applicant_ethnicity_name, co_applicant_ethnicity, applicant_race_name_1, applicant_race_1, applicant_race_name_2, applicant_race_2, applicant_race_name_3, applicant_race_3, applicant_race_name_4, applicant_race_4, applicant_race_name_5, applicant_race_5, co_applicant_race_name_1, co_applicant_race_1, co_applicant_race_name_2, co_applicant_race_2, co_applicant_race_name_3, co_applicant_race_3, co_applicant_race_name_4, co_applicant_race_4, co_applicant_race_name_5, co_applicant_race_5, applicant_sex_name, applicant_sex, co_applicant_sex_name, co_applicant_sex, applicant_income_000s, purchaser_type_name, purchaser_type, denial_reason_name_1, denial_reason_1, denial_reason_name_2, denial_reason_2, denial_reason_name_3, denial_reason_3, rate_spread, hoepa_status_name, hoepa_status, lien_status_name, lien_status, edit_status_name, edit_status, sequence_number, population, minority_population, hud_median_family_income, tract_to_msamd_income, number_of_owner_occupied_units, number_of_1_to_4_family_units, application_date_indicator) FROM 'input.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')

-- Convert the staging data into the correct final types.
-- Blank numeric values become NULL rather than zero.
INSERT INTO Preliminary (
    as_of_year,
    respondent_id,
    agency_name,
    agency_abbr,
    agency_code,
    loan_type_name,
    loan_type,
    property_type_name,
    property_type,
    loan_purpose_name,
    loan_purpose,
    owner_occupancy_name,
    owner_occupancy,
    loan_amount_000s,
    preapproval_name,
    preapproval,
    action_taken_name,
    action_taken,
    msamd_name,
    msamd,
    state_name,
    state_abbr,
    state_code,
    county_name,
    county_code,
    census_tract_number,
    applicant_ethnicity_name,
    applicant_ethnicity,
    co_applicant_ethnicity_name,
    co_applicant_ethnicity,
    applicant_race_name_1,
    applicant_race_1,
    applicant_race_name_2,
    applicant_race_2,
    applicant_race_name_3,
    applicant_race_3,
    applicant_race_name_4,
    applicant_race_4,
    applicant_race_name_5,
    applicant_race_5,
    co_applicant_race_name_1,
    co_applicant_race_1,
    co_applicant_race_name_2,
    co_applicant_race_2,
    co_applicant_race_name_3,
    co_applicant_race_3,
    co_applicant_race_name_4,
    co_applicant_race_4,
    co_applicant_race_name_5,
    co_applicant_race_5,
    applicant_sex_name,
    applicant_sex,
    co_applicant_sex_name,
    co_applicant_sex,
    applicant_income_000s,
    purchaser_type_name,
    purchaser_type,
    denial_reason_name_1,
    denial_reason_1,
    denial_reason_name_2,
    denial_reason_2,
    denial_reason_name_3,
    denial_reason_3,
    rate_spread,
    hoepa_status_name,
    hoepa_status,
    lien_status_name,
    lien_status,
    edit_status_name,
    edit_status,
    sequence_number,
    population,
    minority_population,
    hud_median_family_income,
    tract_to_msamd_income,
    number_of_owner_occupied_units,
    number_of_1_to_4_family_units,
    application_date_indicator
)
SELECT
    NULLIF(as_of_year, '')::INTEGER,
    NULLIF(respondent_id, ''),
    NULLIF(agency_name, ''),
    NULLIF(agency_abbr, ''),
    NULLIF(agency_code, '')::INTEGER,
    NULLIF(loan_type_name, ''),
    NULLIF(loan_type, '')::INTEGER,
    NULLIF(property_type_name, ''),
    NULLIF(property_type, '')::INTEGER,
    NULLIF(loan_purpose_name, ''),
    NULLIF(loan_purpose, '')::INTEGER,
    NULLIF(owner_occupancy_name, ''),
    NULLIF(owner_occupancy, '')::INTEGER,
    NULLIF(loan_amount_000s, '')::INTEGER,
    NULLIF(preapproval_name, ''),
    NULLIF(preapproval, '')::INTEGER,
    NULLIF(action_taken_name, ''),
    NULLIF(action_taken, '')::INTEGER,
    NULLIF(msamd_name, ''),
    NULLIF(msamd, '')::INTEGER,
    NULLIF(state_name, ''),
    NULLIF(state_abbr, ''),
    NULLIF(state_code, '')::INTEGER,
    NULLIF(county_name, ''),
    NULLIF(county_code, '')::INTEGER,
    NULLIF(census_tract_number, ''),
    NULLIF(applicant_ethnicity_name, ''),
    NULLIF(applicant_ethnicity, '')::INTEGER,
    NULLIF(co_applicant_ethnicity_name, ''),
    NULLIF(co_applicant_ethnicity, '')::INTEGER,
    NULLIF(applicant_race_name_1, ''),
    NULLIF(applicant_race_1, '')::INTEGER,
    NULLIF(applicant_race_name_2, ''),
    NULLIF(applicant_race_2, '')::INTEGER,
    NULLIF(applicant_race_name_3, ''),
    NULLIF(applicant_race_3, '')::INTEGER,
    NULLIF(applicant_race_name_4, ''),
    NULLIF(applicant_race_4, '')::INTEGER,
    NULLIF(applicant_race_name_5, ''),
    NULLIF(applicant_race_5, '')::INTEGER,
    NULLIF(co_applicant_race_name_1, ''),
    NULLIF(co_applicant_race_1, '')::INTEGER,
    NULLIF(co_applicant_race_name_2, ''),
    NULLIF(co_applicant_race_2, '')::INTEGER,
    NULLIF(co_applicant_race_name_3, ''),
    NULLIF(co_applicant_race_3, '')::INTEGER,
    NULLIF(co_applicant_race_name_4, ''),
    NULLIF(co_applicant_race_4, '')::INTEGER,
    NULLIF(co_applicant_race_name_5, ''),
    NULLIF(co_applicant_race_5, '')::INTEGER,
    NULLIF(applicant_sex_name, ''),
    NULLIF(applicant_sex, '')::INTEGER,
    NULLIF(co_applicant_sex_name, ''),
    NULLIF(co_applicant_sex, '')::INTEGER,
    NULLIF(applicant_income_000s, '')::INTEGER,
    NULLIF(purchaser_type_name, ''),
    NULLIF(purchaser_type, '')::INTEGER,
    NULLIF(denial_reason_name_1, ''),
    NULLIF(denial_reason_1, '')::INTEGER,
    NULLIF(denial_reason_name_2, ''),
    NULLIF(denial_reason_2, '')::INTEGER,
    NULLIF(denial_reason_name_3, ''),
    NULLIF(denial_reason_3, '')::INTEGER,
    NULLIF(rate_spread, '')::NUMERIC,
    NULLIF(hoepa_status_name, ''),
    NULLIF(hoepa_status, '')::INTEGER,
    NULLIF(lien_status_name, ''),
    NULLIF(lien_status, '')::INTEGER,
    NULLIF(edit_status_name, ''),
    NULLIF(edit_status, '')::INTEGER,
    _import_order,
    NULLIF(population, '')::INTEGER,
    NULLIF(minority_population, '')::NUMERIC,
    NULLIF(hud_median_family_income, '')::INTEGER,
    NULLIF(tract_to_msamd_income, '')::NUMERIC,
    NULLIF(number_of_owner_occupied_units, '')::INTEGER,
    NULLIF(number_of_1_to_4_family_units, '')::INTEGER,
    NULLIF(application_date_indicator, '')::INTEGER
FROM hmda_import_stage
ORDER BY _import_order;

-- Validate sequential primary keys without assuming any state's row count.
DO $$
DECLARE
    row_count BIGINT;
BEGIN
    SELECT COUNT(*) INTO row_count FROM Preliminary;

    IF row_count = 0
       OR (SELECT MIN(sequence_number) FROM Preliminary) <> 1
       OR (SELECT MAX(sequence_number) FROM Preliminary) <> row_count
       OR (SELECT COUNT(DISTINCT sequence_number) FROM Preliminary) <> row_count THEN
        RAISE EXCEPTION 'Import or sequence-number validation failed';
    END IF;
END
$$;

COMMIT;

SELECT
    COUNT(*) AS loaded_rows,
    MIN(sequence_number) AS first_id,
    MAX(sequence_number) AS last_id,
    COUNT(DISTINCT sequence_number) AS unique_ids
FROM Preliminary;

SELECT
    ordinal_position,
    column_name,
    data_type
FROM information_schema.columns
WHERE table_schema = current_schema()
  AND table_name = 'preliminary'
ORDER BY ordinal_position;