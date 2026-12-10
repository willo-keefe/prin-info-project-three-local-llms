-- CS336 Project 2: HMDA normalization (Steps 2 and 3)
-- Builds a BCNF database from the Preliminary table created by import.sql.
-- Does not modify Preliminary. Safe to re-run: drops and rebuilds only the
-- normalized tables below.
--
-- Run in psql (after import.sql):
--   \i normalize.sql
--
-- Design notes:
--   * Every *_name column is moved to a lookup table keyed by its code
--     (Step 2). The application table holds only codes (plus respondent_id).
--   * Applicant and co-applicant use identical code -> name mappings for
--     race, ethnicity and sex, so each pair shares ONE lookup table.
--   * applicant_race_1..5, co_applicant_race_1..5 and denial_reason_1..3 are
--     replaced by join tables that store the original position number
--     (Step 3, first normal form). Position is kept exactly as in the CSV,
--     because 26 rows have gaps (e.g. race 3 present while race 2 is blank).
--   * location_id is a serial key for the 10 location columns, which together
--     form the location's only candidate key (per the assignment).
--   * edit_status gets its own lookup table like every other code. It is empty
--     for 2017 NJ (all blank) but fills automatically for data that has edit
--     codes. application_date_indicator has no name column, so it stays in the
--     application table as a nullable integer.
--   * Nothing is hard-coded to one state or year: every lookup row comes from
--     the data, and checks use only the 78-column HMDA layout.
--   * Types match Project 1 (INTEGER codes, NUMERIC decimals, TEXT tract).
--     NOT NULL is applied to every column that is never blank in the CSV.
--
-- Sources:
-- https://www.postgresql.org/docs/current/ddl-constraints.html
-- https://www.postgresql.org/docs/current/functions-string.html
-- https://files.consumerfinance.gov/hmda-historic-data-dictionaries/lar_record_codes.pdf

\set ON_ERROR_STOP on
\pset pager off
SET client_min_messages = warning;

BEGIN;

DROP TABLE IF EXISTS application_denial_reason, co_applicant_race, applicant_race,
    application, location, edit_status,
    county, state, msamd, agency, loan_type, property_type, loan_purpose,
    owner_occupancy, preapproval, action_taken, ethnicity, race, sex,
    purchaser_type, denial_reason, hoepa_status, lien_status CASCADE;

-- =====================================================================
-- STEP 2: code -> name lookup tables
-- =====================================================================

CREATE TABLE agency (
    agency_code INTEGER PRIMARY KEY,
    agency_name TEXT NOT NULL,
    agency_abbr TEXT NOT NULL
);

CREATE TABLE loan_type (
    loan_type      INTEGER PRIMARY KEY,
    loan_type_name TEXT NOT NULL
);

CREATE TABLE property_type (
    property_type      INTEGER PRIMARY KEY,
    property_type_name TEXT NOT NULL
);

CREATE TABLE loan_purpose (
    loan_purpose      INTEGER PRIMARY KEY,
    loan_purpose_name TEXT NOT NULL
);

CREATE TABLE owner_occupancy (
    owner_occupancy      INTEGER PRIMARY KEY,
    owner_occupancy_name TEXT NOT NULL
);

CREATE TABLE preapproval (
    preapproval      INTEGER PRIMARY KEY,
    preapproval_name TEXT NOT NULL
);

CREATE TABLE action_taken (
    action_taken      INTEGER PRIMARY KEY,
    action_taken_name TEXT NOT NULL
);

-- msamd_name is nullable: msamd 35620 and 37980 have a blank name in the CSV.
CREATE TABLE msamd (
    msamd      INTEGER PRIMARY KEY,
    msamd_name TEXT
);

CREATE TABLE state (
    state_code INTEGER PRIMARY KEY,
    state_name TEXT NOT NULL,
    state_abbr TEXT NOT NULL
);

-- County codes are only unique within a state.
CREATE TABLE county (
    state_code  INTEGER NOT NULL REFERENCES state (state_code),
    county_code INTEGER NOT NULL,
    county_name TEXT NOT NULL,
    PRIMARY KEY (state_code, county_code)
);

-- Shared by applicant_ethnicity and co_applicant_ethnicity.
CREATE TABLE ethnicity (
    ethnicity      INTEGER PRIMARY KEY,
    ethnicity_name TEXT NOT NULL
);

-- Shared by applicant_race_* and co_applicant_race_*.
CREATE TABLE race (
    race      INTEGER PRIMARY KEY,
    race_name TEXT NOT NULL
);

-- Shared by applicant_sex and co_applicant_sex.
CREATE TABLE sex (
    sex      INTEGER PRIMARY KEY,
    sex_name TEXT NOT NULL
);

CREATE TABLE purchaser_type (
    purchaser_type      INTEGER PRIMARY KEY,
    purchaser_type_name TEXT NOT NULL
);

CREATE TABLE denial_reason (
    denial_reason      INTEGER PRIMARY KEY,
    denial_reason_name TEXT NOT NULL
);

CREATE TABLE hoepa_status (
    hoepa_status      INTEGER PRIMARY KEY,
    hoepa_status_name TEXT NOT NULL
);

CREATE TABLE lien_status (
    lien_status      INTEGER PRIMARY KEY,
    lien_status_name TEXT NOT NULL
);

-- edit_status is blank in every row of the 2017 NJ file, so this table is
-- empty there; edit_status_name is nullable because it is never filled in.
CREATE TABLE edit_status (
    edit_status      INTEGER PRIMARY KEY,
    edit_status_name TEXT
);

-- Populate lookup tables from the data (codes actually present in the CSV).
INSERT INTO agency
SELECT DISTINCT agency_code, agency_name, agency_abbr FROM Preliminary;

INSERT INTO loan_type
SELECT DISTINCT loan_type, loan_type_name FROM Preliminary;

INSERT INTO property_type
SELECT DISTINCT property_type, property_type_name FROM Preliminary;

INSERT INTO loan_purpose
SELECT DISTINCT loan_purpose, loan_purpose_name FROM Preliminary;

INSERT INTO owner_occupancy
SELECT DISTINCT owner_occupancy, owner_occupancy_name FROM Preliminary;

INSERT INTO preapproval
SELECT DISTINCT preapproval, preapproval_name FROM Preliminary;

INSERT INTO action_taken
SELECT DISTINCT action_taken, action_taken_name FROM Preliminary;

INSERT INTO msamd
SELECT DISTINCT msamd, msamd_name FROM Preliminary WHERE msamd IS NOT NULL;

INSERT INTO state
SELECT DISTINCT state_code, state_name, state_abbr FROM Preliminary;

INSERT INTO county
SELECT DISTINCT state_code, county_code, county_name
FROM Preliminary WHERE county_code IS NOT NULL;

INSERT INTO ethnicity
SELECT applicant_ethnicity, applicant_ethnicity_name FROM Preliminary
UNION
SELECT co_applicant_ethnicity, co_applicant_ethnicity_name FROM Preliminary;

INSERT INTO race
SELECT code, name FROM (
    SELECT applicant_race_1 AS code, applicant_race_name_1 AS name FROM Preliminary
    UNION SELECT applicant_race_2, applicant_race_name_2 FROM Preliminary
    UNION SELECT applicant_race_3, applicant_race_name_3 FROM Preliminary
    UNION SELECT applicant_race_4, applicant_race_name_4 FROM Preliminary
    UNION SELECT applicant_race_5, applicant_race_name_5 FROM Preliminary
    UNION SELECT co_applicant_race_1, co_applicant_race_name_1 FROM Preliminary
    UNION SELECT co_applicant_race_2, co_applicant_race_name_2 FROM Preliminary
    UNION SELECT co_applicant_race_3, co_applicant_race_name_3 FROM Preliminary
    UNION SELECT co_applicant_race_4, co_applicant_race_name_4 FROM Preliminary
    UNION SELECT co_applicant_race_5, co_applicant_race_name_5 FROM Preliminary
) r
WHERE code IS NOT NULL;

INSERT INTO sex
SELECT applicant_sex, applicant_sex_name FROM Preliminary
UNION
SELECT co_applicant_sex, co_applicant_sex_name FROM Preliminary;

INSERT INTO purchaser_type
SELECT DISTINCT purchaser_type, purchaser_type_name FROM Preliminary;

INSERT INTO denial_reason
SELECT code, name FROM (
    SELECT denial_reason_1 AS code, denial_reason_name_1 AS name FROM Preliminary
    UNION SELECT denial_reason_2, denial_reason_name_2 FROM Preliminary
    UNION SELECT denial_reason_3, denial_reason_name_3 FROM Preliminary
) d
WHERE code IS NOT NULL;

INSERT INTO hoepa_status
SELECT DISTINCT hoepa_status, hoepa_status_name FROM Preliminary;

INSERT INTO lien_status
SELECT DISTINCT lien_status, lien_status_name FROM Preliminary;

INSERT INTO edit_status
SELECT DISTINCT edit_status, edit_status_name
FROM Preliminary WHERE edit_status IS NOT NULL;

-- =====================================================================
-- STEP 3: location, application, and first-normal-form join tables
-- =====================================================================

-- The 10 location columns together are the only candidate key, so they are
-- UNIQUE (NULLS NOT DISTINCT, since blank values are part of a location).
CREATE TABLE location (
    location_id                    SERIAL PRIMARY KEY,
    county_code                    INTEGER,
    msamd                          INTEGER REFERENCES msamd (msamd),
    state_code                     INTEGER NOT NULL REFERENCES state (state_code),
    census_tract_number            TEXT,
    population                     INTEGER,
    minority_population            NUMERIC,
    hud_median_family_income       INTEGER,
    tract_to_msamd_income          NUMERIC,
    number_of_owner_occupied_units INTEGER,
    number_of_1_to_4_family_units  INTEGER,
    FOREIGN KEY (state_code, county_code) REFERENCES county (state_code, county_code),
    CONSTRAINT location_candidate_key UNIQUE NULLS NOT DISTINCT (
        county_code, msamd, state_code, census_tract_number, population,
        minority_population, hud_median_family_income, tract_to_msamd_income,
        number_of_owner_occupied_units, number_of_1_to_4_family_units)
);

-- Give every Preliminary row its location number. DENSE_RANK gives rows the
-- same number exactly when all 10 location columns are equal, and it treats
-- two blanks (NULLs) as equal, so no text tricks are needed and nothing
-- depends on what the values look like.
CREATE TEMP TABLE location_match ON COMMIT DROP AS
SELECT sequence_number,
       DENSE_RANK() OVER (ORDER BY state_code, county_code, census_tract_number,
           msamd, population, minority_population, hud_median_family_income,
           tract_to_msamd_income, number_of_owner_occupied_units,
           number_of_1_to_4_family_units)::INTEGER AS location_id,
       county_code, msamd, state_code, census_tract_number, population,
       minority_population, hud_median_family_income, tract_to_msamd_income,
       number_of_owner_occupied_units, number_of_1_to_4_family_units
FROM Preliminary;

CREATE INDEX ON location_match (sequence_number);

INSERT INTO location (
    location_id, county_code, msamd, state_code, census_tract_number, population,
    minority_population, hud_median_family_income, tract_to_msamd_income,
    number_of_owner_occupied_units, number_of_1_to_4_family_units)
SELECT DISTINCT ON (location_id)
    location_id, county_code, msamd, state_code, census_tract_number, population,
    minority_population, hud_median_family_income, tract_to_msamd_income,
    number_of_owner_occupied_units, number_of_1_to_4_family_units
FROM location_match
ORDER BY location_id;

-- Keep the SERIAL counter after the highest id so later inserts get new ids.
SELECT setval(pg_get_serial_sequence('location', 'location_id'),
              COALESCE((SELECT MAX(location_id) FROM location), 0) + 1, false);

-- Main table: codes only (plus respondent_id). sequence_number is the
-- generated application key from Project 1.
CREATE TABLE application (
    sequence_number        INTEGER PRIMARY KEY,
    as_of_year             INTEGER NOT NULL,
    respondent_id          TEXT    NOT NULL,
    agency_code            INTEGER NOT NULL REFERENCES agency (agency_code),
    loan_type              INTEGER NOT NULL REFERENCES loan_type (loan_type),
    property_type          INTEGER NOT NULL REFERENCES property_type (property_type),
    loan_purpose           INTEGER NOT NULL REFERENCES loan_purpose (loan_purpose),
    owner_occupancy        INTEGER NOT NULL REFERENCES owner_occupancy (owner_occupancy),
    loan_amount_000s       INTEGER,
    preapproval            INTEGER NOT NULL REFERENCES preapproval (preapproval),
    action_taken           INTEGER NOT NULL REFERENCES action_taken (action_taken),
    location_id            INTEGER NOT NULL REFERENCES location (location_id),
    applicant_ethnicity    INTEGER NOT NULL REFERENCES ethnicity (ethnicity),
    co_applicant_ethnicity INTEGER NOT NULL REFERENCES ethnicity (ethnicity),
    applicant_sex          INTEGER NOT NULL REFERENCES sex (sex),
    co_applicant_sex       INTEGER NOT NULL REFERENCES sex (sex),
    applicant_income_000s  INTEGER,
    purchaser_type         INTEGER NOT NULL REFERENCES purchaser_type (purchaser_type),
    rate_spread            NUMERIC,
    hoepa_status           INTEGER NOT NULL REFERENCES hoepa_status (hoepa_status),
    lien_status            INTEGER NOT NULL REFERENCES lien_status (lien_status),
    edit_status            INTEGER REFERENCES edit_status (edit_status),
    application_date_indicator INTEGER
);

INSERT INTO application
SELECT
    p.sequence_number, p.as_of_year, p.respondent_id, p.agency_code,
    p.loan_type, p.property_type, p.loan_purpose, p.owner_occupancy,
    p.loan_amount_000s, p.preapproval, p.action_taken, l.location_id,
    p.applicant_ethnicity, p.co_applicant_ethnicity,
    p.applicant_sex, p.co_applicant_sex, p.applicant_income_000s,
    p.purchaser_type, p.rate_spread, p.hoepa_status, p.lien_status,
    p.edit_status, p.application_date_indicator
FROM Preliminary AS p
JOIN location_match AS l ON l.sequence_number = p.sequence_number
ORDER BY p.sequence_number;

-- 1NF join tables: one row per non-blank race / denial reason, keeping the
-- original position (race_number 1-5, denial_reason_number 1-3).
CREATE TABLE applicant_race (
    sequence_number INTEGER NOT NULL REFERENCES application (sequence_number),
    race            INTEGER NOT NULL REFERENCES race (race),
    race_number     INTEGER NOT NULL CHECK (race_number BETWEEN 1 AND 5),
    PRIMARY KEY (sequence_number, race_number)
);

CREATE TABLE co_applicant_race (
    sequence_number INTEGER NOT NULL REFERENCES application (sequence_number),
    race            INTEGER NOT NULL REFERENCES race (race),
    race_number     INTEGER NOT NULL CHECK (race_number BETWEEN 1 AND 5),
    PRIMARY KEY (sequence_number, race_number)
);

CREATE TABLE application_denial_reason (
    sequence_number      INTEGER NOT NULL REFERENCES application (sequence_number),
    denial_reason        INTEGER NOT NULL REFERENCES denial_reason (denial_reason),
    denial_reason_number INTEGER NOT NULL CHECK (denial_reason_number BETWEEN 1 AND 3),
    PRIMARY KEY (sequence_number, denial_reason_number)
);

INSERT INTO applicant_race (sequence_number, race, race_number)
SELECT sequence_number, race, race_number FROM (
    SELECT sequence_number, applicant_race_1 AS race, 1 AS race_number FROM Preliminary
    UNION ALL SELECT sequence_number, applicant_race_2, 2 FROM Preliminary
    UNION ALL SELECT sequence_number, applicant_race_3, 3 FROM Preliminary
    UNION ALL SELECT sequence_number, applicant_race_4, 4 FROM Preliminary
    UNION ALL SELECT sequence_number, applicant_race_5, 5 FROM Preliminary
) r
WHERE race IS NOT NULL
ORDER BY sequence_number, race_number;

INSERT INTO co_applicant_race (sequence_number, race, race_number)
SELECT sequence_number, race, race_number FROM (
    SELECT sequence_number, co_applicant_race_1 AS race, 1 AS race_number FROM Preliminary
    UNION ALL SELECT sequence_number, co_applicant_race_2, 2 FROM Preliminary
    UNION ALL SELECT sequence_number, co_applicant_race_3, 3 FROM Preliminary
    UNION ALL SELECT sequence_number, co_applicant_race_4, 4 FROM Preliminary
    UNION ALL SELECT sequence_number, co_applicant_race_5, 5 FROM Preliminary
) r
WHERE race IS NOT NULL
ORDER BY sequence_number, race_number;

INSERT INTO application_denial_reason (sequence_number, denial_reason, denial_reason_number)
SELECT sequence_number, denial_reason, denial_reason_number FROM (
    SELECT sequence_number, denial_reason_1 AS denial_reason, 1 AS denial_reason_number FROM Preliminary
    UNION ALL SELECT sequence_number, denial_reason_2, 2 FROM Preliminary
    UNION ALL SELECT sequence_number, denial_reason_3, 3 FROM Preliminary
) d
WHERE denial_reason IS NOT NULL
ORDER BY sequence_number, denial_reason_number;

-- Validation: every Preliminary row became exactly one application row, and
-- every non-blank race / denial value became exactly one join-table row.
DO $$
BEGIN
    IF (SELECT COUNT(*) FROM application) <> (SELECT COUNT(*) FROM Preliminary) THEN
        RAISE EXCEPTION 'application row count does not match Preliminary';
    END IF;
    -- Every application must point at a location identical to its source row.
    IF EXISTS (
        SELECT 1 FROM Preliminary p
        JOIN application a ON a.sequence_number = p.sequence_number
        JOIN location l ON l.location_id = a.location_id
        WHERE (p.county_code, p.msamd, p.state_code, p.census_tract_number,
               p.population, p.minority_population, p.hud_median_family_income,
               p.tract_to_msamd_income, p.number_of_owner_occupied_units,
               p.number_of_1_to_4_family_units)
          IS DISTINCT FROM
              (l.county_code, l.msamd, l.state_code, l.census_tract_number,
               l.population, l.minority_population, l.hud_median_family_income,
               l.tract_to_msamd_income, l.number_of_owner_occupied_units,
               l.number_of_1_to_4_family_units)) THEN
        RAISE EXCEPTION 'location matching failed';
    END IF;
    IF (SELECT COUNT(*) FROM applicant_race) <> (SELECT
            COUNT(applicant_race_1) + COUNT(applicant_race_2) + COUNT(applicant_race_3)
          + COUNT(applicant_race_4) + COUNT(applicant_race_5) FROM Preliminary) THEN
        RAISE EXCEPTION 'applicant_race row count mismatch';
    END IF;
    IF (SELECT COUNT(*) FROM co_applicant_race) <> (SELECT
            COUNT(co_applicant_race_1) + COUNT(co_applicant_race_2) + COUNT(co_applicant_race_3)
          + COUNT(co_applicant_race_4) + COUNT(co_applicant_race_5) FROM Preliminary) THEN
        RAISE EXCEPTION 'co_applicant_race row count mismatch';
    END IF;
    IF (SELECT COUNT(*) FROM application_denial_reason) <> (SELECT
            COUNT(denial_reason_1) + COUNT(denial_reason_2) + COUNT(denial_reason_3)
          FROM Preliminary) THEN
        RAISE EXCEPTION 'application_denial_reason row count mismatch';
    END IF;
END
$$;

COMMIT;

-- Summary of the normalized database.
SELECT * FROM (
SELECT 'application' AS table_name, COUNT(*) AS row_count FROM application
UNION ALL SELECT 'location', COUNT(*) FROM location
UNION ALL SELECT 'applicant_race', COUNT(*) FROM applicant_race
UNION ALL SELECT 'co_applicant_race', COUNT(*) FROM co_applicant_race
UNION ALL SELECT 'application_denial_reason', COUNT(*) FROM application_denial_reason
UNION ALL SELECT 'agency', COUNT(*) FROM agency
UNION ALL SELECT 'loan_type', COUNT(*) FROM loan_type
UNION ALL SELECT 'property_type', COUNT(*) FROM property_type
UNION ALL SELECT 'loan_purpose', COUNT(*) FROM loan_purpose
UNION ALL SELECT 'owner_occupancy', COUNT(*) FROM owner_occupancy
UNION ALL SELECT 'preapproval', COUNT(*) FROM preapproval
UNION ALL SELECT 'action_taken', COUNT(*) FROM action_taken
UNION ALL SELECT 'msamd', COUNT(*) FROM msamd
UNION ALL SELECT 'state', COUNT(*) FROM state
UNION ALL SELECT 'county', COUNT(*) FROM county
UNION ALL SELECT 'ethnicity', COUNT(*) FROM ethnicity
UNION ALL SELECT 'race', COUNT(*) FROM race
UNION ALL SELECT 'sex', COUNT(*) FROM sex
UNION ALL SELECT 'purchaser_type', COUNT(*) FROM purchaser_type
UNION ALL SELECT 'denial_reason', COUNT(*) FROM denial_reason
UNION ALL SELECT 'hoepa_status', COUNT(*) FROM hoepa_status
UNION ALL SELECT 'lien_status', COUNT(*) FROM lien_status
UNION ALL SELECT 'edit_status', COUNT(*) FROM edit_status
) t ORDER BY row_count DESC, table_name;
