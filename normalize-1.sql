-- =====================================================================
-- 01_preliminary_table.sql   (PostgreSQL / psql)
-- Loads the original HMDA CSV into one flat "preliminary" table with the
-- correct types and NULL status. Every row gets a unique application key.
--
-- Run from the folder that contains the CSV:
--     psql -d yourdb -f 01_preliminary_table.sql
-- =====================================================================

-- Some servers (e.g. ilab) cancel long statements. Turn the limit off for this session.
SET statement_timeout = 0;

DROP TABLE IF EXISTS hmda_prelim;
DROP TABLE IF EXISTS hmda_raw;

-- Staging table: everything is text, because the CSV quotes every value and
-- writes empty strings ("") for missing data.
CREATE TABLE hmda_raw (
	as_of_year text,
	respondent_id text,
	agency_name text,
	agency_abbr text,
	agency_code text,
	loan_type_name text,
	loan_type text,
	property_type_name text,
	property_type text,
	loan_purpose_name text,
	loan_purpose text,
	owner_occupancy_name text,
	owner_occupancy text,
	loan_amount_000s text,
	preapproval_name text,
	preapproval text,
	action_taken_name text,
	action_taken text,
	msamd_name text,
	msamd text,
	state_name text,
	state_abbr text,
	state_code text,
	county_name text,
	county_code text,
	census_tract_number text,
	applicant_ethnicity_name text,
	applicant_ethnicity text,
	co_applicant_ethnicity_name text,
	co_applicant_ethnicity text,
	applicant_race_name_1 text,
	applicant_race_1 text,
	applicant_race_name_2 text,
	applicant_race_2 text,
	applicant_race_name_3 text,
	applicant_race_3 text,
	applicant_race_name_4 text,
	applicant_race_4 text,
	applicant_race_name_5 text,
	applicant_race_5 text,
	co_applicant_race_name_1 text,
	co_applicant_race_1 text,
	co_applicant_race_name_2 text,
	co_applicant_race_2 text,
	co_applicant_race_name_3 text,
	co_applicant_race_3 text,
	co_applicant_race_name_4 text,
	co_applicant_race_4 text,
	co_applicant_race_name_5 text,
	co_applicant_race_5 text,
	applicant_sex_name text,
	applicant_sex text,
	co_applicant_sex_name text,
	co_applicant_sex text,
	applicant_income_000s text,
	purchaser_type_name text,
	purchaser_type text,
	denial_reason_name_1 text,
	denial_reason_1 text,
	denial_reason_name_2 text,
	denial_reason_2 text,
	denial_reason_name_3 text,
	denial_reason_3 text,
	rate_spread text,
	hoepa_status_name text,
	hoepa_status text,
	lien_status_name text,
	lien_status text,
	edit_status_name text,
	edit_status text,
	sequence_number text,
	population text,
	minority_population text,
	hud_median_family_income text,
	tract_to_msamd_income text,
	number_of_owner_occupied_units text,
	number_of_1_to_4_family_units text,
	application_date_indicator text
);

\copy hmda_raw FROM 'hmda_2017_nj_all-records_labels.csv' WITH (FORMAT csv, HEADER true)

-- Preliminary table with the real types. Empty strings become NULL.
CREATE TABLE hmda_prelim (
	as_of_year smallint,
	respondent_id varchar(10),
	agency_name varchar(50),
	agency_abbr varchar(4),
	agency_code smallint,
	loan_type_name varchar(90),
	loan_type smallint,
	property_type_name varchar(90),
	property_type smallint,
	loan_purpose_name varchar(90),
	loan_purpose smallint,
	owner_occupancy_name varchar(90),
	owner_occupancy smallint,
	loan_amount_000s integer,
	preapproval_name varchar(90),
	preapproval smallint,
	action_taken_name varchar(90),
	action_taken smallint,
	msamd_name varchar(90),
	msamd integer,
	state_name varchar(20),
	state_abbr varchar(2),
	state_code smallint,
	county_name varchar(90),
	county_code smallint,
	census_tract_number numeric(6,2),
	applicant_ethnicity_name varchar(90),
	applicant_ethnicity smallint,
	co_applicant_ethnicity_name varchar(90),
	co_applicant_ethnicity smallint,
	applicant_race_name_1 varchar(90),
	applicant_race_1 smallint,
	applicant_race_name_2 varchar(90),
	applicant_race_2 smallint,
	applicant_race_name_3 varchar(90),
	applicant_race_3 smallint,
	applicant_race_name_4 varchar(90),
	applicant_race_4 smallint,
	applicant_race_name_5 varchar(90),
	applicant_race_5 smallint,
	co_applicant_race_name_1 varchar(90),
	co_applicant_race_1 smallint,
	co_applicant_race_name_2 varchar(90),
	co_applicant_race_2 smallint,
	co_applicant_race_name_3 varchar(90),
	co_applicant_race_3 smallint,
	co_applicant_race_name_4 varchar(90),
	co_applicant_race_4 smallint,
	co_applicant_race_name_5 varchar(90),
	co_applicant_race_5 smallint,
	applicant_sex_name varchar(90),
	applicant_sex smallint,
	co_applicant_sex_name varchar(90),
	co_applicant_sex smallint,
	applicant_income_000s integer,
	purchaser_type_name varchar(90),
	purchaser_type smallint,
	denial_reason_name_1 varchar(90),
	denial_reason_1 smallint,
	denial_reason_name_2 varchar(90),
	denial_reason_2 smallint,
	denial_reason_name_3 varchar(90),
	denial_reason_3 smallint,
	rate_spread numeric(4,2),
	hoepa_status_name varchar(90),
	hoepa_status smallint,
	lien_status_name varchar(90),
	lien_status smallint,
	edit_status_name varchar(90),
	edit_status smallint,
	sequence_number integer,
	population integer,
	minority_population double precision,
	hud_median_family_income integer,
	tract_to_msamd_income double precision,
	number_of_owner_occupied_units integer,
	number_of_1_to_4_family_units integer,
	application_date_indicator smallint
);

INSERT INTO hmda_prelim
SELECT
NULLIF(as_of_year, '')::smallint,
NULLIF(respondent_id, '')::varchar(10),
NULLIF(agency_name, '')::varchar(50),
NULLIF(agency_abbr, '')::varchar(4),
NULLIF(agency_code, '')::smallint,
NULLIF(loan_type_name, '')::varchar(90),
NULLIF(loan_type, '')::smallint,
NULLIF(property_type_name, '')::varchar(90),
NULLIF(property_type, '')::smallint,
NULLIF(loan_purpose_name, '')::varchar(90),
NULLIF(loan_purpose, '')::smallint,
NULLIF(owner_occupancy_name, '')::varchar(90),
NULLIF(owner_occupancy, '')::smallint,
NULLIF(loan_amount_000s, '')::integer,
NULLIF(preapproval_name, '')::varchar(90),
NULLIF(preapproval, '')::smallint,
NULLIF(action_taken_name, '')::varchar(90),
NULLIF(action_taken, '')::smallint,
NULLIF(msamd_name, '')::varchar(90),
NULLIF(msamd, '')::integer,
NULLIF(state_name, '')::varchar(20),
NULLIF(state_abbr, '')::varchar(2),
NULLIF(state_code, '')::smallint,
NULLIF(county_name, '')::varchar(90),
NULLIF(county_code, '')::smallint,
NULLIF(census_tract_number, '')::numeric(6,2),
NULLIF(applicant_ethnicity_name, '')::varchar(90),
NULLIF(applicant_ethnicity, '')::smallint,
NULLIF(co_applicant_ethnicity_name, '')::varchar(90),
NULLIF(co_applicant_ethnicity, '')::smallint,
NULLIF(applicant_race_name_1, '')::varchar(90),
NULLIF(applicant_race_1, '')::smallint,
NULLIF(applicant_race_name_2, '')::varchar(90),
NULLIF(applicant_race_2, '')::smallint,
NULLIF(applicant_race_name_3, '')::varchar(90),
NULLIF(applicant_race_3, '')::smallint,
NULLIF(applicant_race_name_4, '')::varchar(90),
NULLIF(applicant_race_4, '')::smallint,
NULLIF(applicant_race_name_5, '')::varchar(90),
NULLIF(applicant_race_5, '')::smallint,
NULLIF(co_applicant_race_name_1, '')::varchar(90),
NULLIF(co_applicant_race_1, '')::smallint,
NULLIF(co_applicant_race_name_2, '')::varchar(90),
NULLIF(co_applicant_race_2, '')::smallint,
NULLIF(co_applicant_race_name_3, '')::varchar(90),
NULLIF(co_applicant_race_3, '')::smallint,
NULLIF(co_applicant_race_name_4, '')::varchar(90),
NULLIF(co_applicant_race_4, '')::smallint,
NULLIF(co_applicant_race_name_5, '')::varchar(90),
NULLIF(co_applicant_race_5, '')::smallint,
NULLIF(applicant_sex_name, '')::varchar(90),
NULLIF(applicant_sex, '')::smallint,
NULLIF(co_applicant_sex_name, '')::varchar(90),
NULLIF(co_applicant_sex, '')::smallint,
NULLIF(applicant_income_000s, '')::integer,
NULLIF(purchaser_type_name, '')::varchar(90),
NULLIF(purchaser_type, '')::smallint,
NULLIF(denial_reason_name_1, '')::varchar(90),
NULLIF(denial_reason_1, '')::smallint,
NULLIF(denial_reason_name_2, '')::varchar(90),
NULLIF(denial_reason_2, '')::smallint,
NULLIF(denial_reason_name_3, '')::varchar(90),
NULLIF(denial_reason_3, '')::smallint,
NULLIF(rate_spread, '')::numeric(4,2),
NULLIF(hoepa_status_name, '')::varchar(90),
NULLIF(hoepa_status, '')::smallint,
NULLIF(lien_status_name, '')::varchar(90),
NULLIF(lien_status, '')::smallint,
NULLIF(edit_status_name, '')::varchar(90),
NULLIF(edit_status, '')::smallint,
NULL::integer,
NULLIF(population, '')::integer,
NULLIF(minority_population, '')::double precision,
NULLIF(hud_median_family_income, '')::integer,
NULLIF(tract_to_msamd_income, '')::double precision,
NULLIF(number_of_owner_occupied_units, '')::integer,
NULLIF(number_of_1_to_4_family_units, '')::integer,
NULLIF(application_date_indicator, '')::smallint
FROM hmda_raw;

-- sequence_number is NULL in the original CSV for every row, so it is
-- re-used as the unique application key (1..N) - the key the ER diagram uses.
UPDATE hmda_prelim p
SET sequence_number = r.rn
FROM (SELECT ctid AS id, row_number() OVER () AS rn FROM hmda_prelim) r
WHERE p.ctid = r.id;

ALTER TABLE hmda_prelim ALTER COLUMN sequence_number SET NOT NULL;
ALTER TABLE hmda_prelim ADD PRIMARY KEY (sequence_number);

DROP TABLE hmda_raw;

SELECT count(*) AS prelim_rows FROM hmda_prelim;


-- =====================================================================
-- 02_normalize.sql   (PostgreSQL)
-- Builds the normalized (BCNF) HMDA database from hmda_prelim
-- (created by 01_preliminary_table.sql). Matches the Step 1 ER diagram.
--
--   psql -d yourdb -f 02_normalize.sql
-- =====================================================================

-- Start clean (children first)
DROP TABLE IF EXISTS denial, co_applicant_race, applicant_race, application,
location, edit_status, agency, loan_type, property_type,
loan_purpose, owner_occupancy, preapproval, action_taken, purchaser_type,
hoepa_status, lien_status, ethnicity, sex, race, denial_reason,
county, msamd, state CASCADE;
DROP FUNCTION IF EXISTS location_key(int, int, int, numeric, int, double precision, int, double precision, int, int);

-- ---------------------------------------------------------------------
-- STEP 2: code -> name tables. The main table keeps only the codes.
-- ---------------------------------------------------------------------
CREATE TABLE state (
	state_code  smallint    PRIMARY KEY,
	state_name  varchar(20) NOT NULL,
	state_abbr  varchar(2)  NOT NULL
);
-- Weak entity of state (identifying relationship): county_code is only unique
-- within a state, so the key is (state_code, county_code).
CREATE TABLE county (
	state_code  smallint    NOT NULL REFERENCES state(state_code),
	county_code smallint    NOT NULL,
	county_name varchar(30) NOT NULL,
	PRIMARY KEY (state_code, county_code)
);
CREATE TABLE msamd (
	msamd       integer     PRIMARY KEY,
	msamd_name  varchar(60)               -- NULL for two msamd codes in the data
);
CREATE TABLE agency (
	agency_code smallint    PRIMARY KEY,
	agency_name varchar(50) NOT NULL,
	agency_abbr varchar(4)  NOT NULL
);
CREATE TABLE loan_type        (loan_type        smallint PRIMARY KEY, loan_type_name        varchar(30) NOT NULL);
CREATE TABLE property_type    (property_type    smallint PRIMARY KEY, property_type_name    varchar(70) NOT NULL);
CREATE TABLE loan_purpose     (loan_purpose     smallint PRIMARY KEY, loan_purpose_name     varchar(30) NOT NULL);
CREATE TABLE owner_occupancy  (owner_occupancy  smallint PRIMARY KEY, owner_occupancy_name  varchar(60) NOT NULL);
CREATE TABLE preapproval      (preapproval      smallint PRIMARY KEY, preapproval_name      varchar(40) NOT NULL);
CREATE TABLE action_taken     (action_taken     smallint PRIMARY KEY, action_taken_name     varchar(60) NOT NULL);
CREATE TABLE purchaser_type   (purchaser_type   smallint PRIMARY KEY, purchaser_type_name   varchar(90) NOT NULL);
CREATE TABLE hoepa_status     (hoepa_status     smallint PRIMARY KEY, hoepa_status_name     varchar(30) NOT NULL);
CREATE TABLE lien_status      (lien_status      smallint PRIMARY KEY, lien_status_name      varchar(40) NOT NULL);
-- Shared by applicant AND co-applicant (same code -> name mapping in the CSV)
CREATE TABLE ethnicity        (ethnicity        smallint PRIMARY KEY, ethnicity_name        varchar(90) NOT NULL);
CREATE TABLE sex              (sex              smallint PRIMARY KEY, sex_name              varchar(90) NOT NULL);
CREATE TABLE race             (race             smallint PRIMARY KEY, race_name             varchar(90) NOT NULL);
CREATE TABLE denial_reason    (denial_reason    smallint PRIMARY KEY, denial_reason_name    varchar(60) NOT NULL);
-- edit_status / edit_status_name are NULL in every CSV row, so this table
-- stays empty and application.edit_status is always NULL.
CREATE TABLE edit_status      (edit_status      smallint PRIMARY KEY, edit_status_name      varchar(60) NOT NULL);

INSERT INTO state (state_code, state_name, state_abbr)
SELECT DISTINCT state_code, state_name, state_abbr FROM hmda_prelim;          -- NJ only

INSERT INTO county (state_code, county_code, county_name)
SELECT DISTINCT state_code, county_code, county_name FROM hmda_prelim WHERE county_code IS NOT NULL;

INSERT INTO msamd (msamd, msamd_name)
SELECT DISTINCT msamd, msamd_name FROM hmda_prelim WHERE msamd IS NOT NULL;

INSERT INTO agency          SELECT DISTINCT agency_code, agency_name, agency_abbr FROM hmda_prelim;
INSERT INTO loan_type       SELECT DISTINCT loan_type, loan_type_name FROM hmda_prelim;
INSERT INTO property_type   SELECT DISTINCT property_type, property_type_name FROM hmda_prelim;
INSERT INTO loan_purpose    SELECT DISTINCT loan_purpose, loan_purpose_name FROM hmda_prelim;
INSERT INTO owner_occupancy SELECT DISTINCT owner_occupancy, owner_occupancy_name FROM hmda_prelim;
INSERT INTO preapproval     SELECT DISTINCT preapproval, preapproval_name FROM hmda_prelim;
INSERT INTO action_taken    SELECT DISTINCT action_taken, action_taken_name FROM hmda_prelim;
INSERT INTO purchaser_type  SELECT DISTINCT purchaser_type, purchaser_type_name FROM hmda_prelim;
INSERT INTO hoepa_status    SELECT DISTINCT hoepa_status, hoepa_status_name FROM hmda_prelim;
INSERT INTO lien_status     SELECT DISTINCT lien_status, lien_status_name FROM hmda_prelim;

INSERT INTO ethnicity
SELECT applicant_ethnicity, applicant_ethnicity_name FROM hmda_prelim
UNION
SELECT co_applicant_ethnicity, co_applicant_ethnicity_name FROM hmda_prelim;

INSERT INTO sex
SELECT applicant_sex, applicant_sex_name FROM hmda_prelim
UNION
SELECT co_applicant_sex, co_applicant_sex_name FROM hmda_prelim;

INSERT INTO race
SELECT applicant_race_1, applicant_race_name_1 FROM hmda_prelim WHERE applicant_race_1 IS NOT NULL
UNION SELECT applicant_race_2, applicant_race_name_2 FROM hmda_prelim WHERE applicant_race_2 IS NOT NULL
UNION SELECT applicant_race_3, applicant_race_name_3 FROM hmda_prelim WHERE applicant_race_3 IS NOT NULL
UNION SELECT applicant_race_4, applicant_race_name_4 FROM hmda_prelim WHERE applicant_race_4 IS NOT NULL
UNION SELECT applicant_race_5, applicant_race_name_5 FROM hmda_prelim WHERE applicant_race_5 IS NOT NULL
UNION SELECT co_applicant_race_1, co_applicant_race_name_1 FROM hmda_prelim WHERE co_applicant_race_1 IS NOT NULL
UNION SELECT co_applicant_race_2, co_applicant_race_name_2 FROM hmda_prelim WHERE co_applicant_race_2 IS NOT NULL
UNION SELECT co_applicant_race_3, co_applicant_race_name_3 FROM hmda_prelim WHERE co_applicant_race_3 IS NOT NULL
UNION SELECT co_applicant_race_4, co_applicant_race_name_4 FROM hmda_prelim WHERE co_applicant_race_4 IS NOT NULL
UNION SELECT co_applicant_race_5, co_applicant_race_name_5 FROM hmda_prelim WHERE co_applicant_race_5 IS NOT NULL;

INSERT INTO denial_reason
SELECT denial_reason_1, denial_reason_name_1 FROM hmda_prelim WHERE denial_reason_1 IS NOT NULL
UNION SELECT denial_reason_2, denial_reason_name_2 FROM hmda_prelim WHERE denial_reason_2 IS NOT NULL
UNION SELECT denial_reason_3, denial_reason_name_3 FROM hmda_prelim WHERE denial_reason_3 IS NOT NULL;

-- ---------------------------------------------------------------------
-- STEP 3: location table (new key location_id)
-- No single column determines the location, so the ten location columns
-- together identify it. NULLs are treated as equal values so a tract with
-- missing data still maps to exactly one location row.
-- ---------------------------------------------------------------------
CREATE TABLE location (
	location_id                    integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
	county_code                    smallint,
	msamd                          integer          REFERENCES msamd(msamd),
	state_code                     smallint NOT NULL REFERENCES state(state_code),
	census_tract_number            numeric(6,2),
	population                     integer,
	minority_population            double precision,
	hud_median_family_income       integer,
	tract_to_msamd_income          double precision,
	number_of_owner_occupied_units integer,
	number_of_1_to_4_family_units  integer,
	-- Composite foreign key. When county_code is NULL (no county in the CSV) the
	-- constraint is not checked, so a location with no county is allowed.
	FOREIGN KEY (state_code, county_code) REFERENCES county(state_code, county_code)
);

-- Builds one text key from the ten location columns (NULL shown as '~').
-- Used to match each application row to its location_id.
CREATE FUNCTION location_key(c int, m int, s int, t numeric, p int, mp double precision,
	h int, r double precision, o int, f int)
RETURNS text LANGUAGE sql IMMUTABLE AS $$
SELECT concat_ws('|', COALESCE(c::text,'~'), COALESCE(m::text,'~'), COALESCE(s::text,'~'),
	COALESCE(t::text,'~'), COALESCE(p::text,'~'), COALESCE(mp::text,'~'),
	COALESCE(h::text,'~'), COALESCE(r::text,'~'), COALESCE(o::text,'~'),
	COALESCE(f::text,'~'))
$$;

INSERT INTO location (county_code, msamd, state_code, census_tract_number, population,
	minority_population, hud_median_family_income, tract_to_msamd_income,
	number_of_owner_occupied_units, number_of_1_to_4_family_units)
SELECT DISTINCT county_code, msamd, state_code, census_tract_number, population,
minority_population, hud_median_family_income, tract_to_msamd_income,
number_of_owner_occupied_units, number_of_1_to_4_family_units
FROM hmda_prelim;

-- Two different locations can never have the same ten values
CREATE UNIQUE INDEX location_unique_values ON location (
	location_key(county_code, msamd, state_code, census_tract_number, population,
		minority_population, hud_median_family_income, tract_to_msamd_income,
		number_of_owner_occupied_units, number_of_1_to_4_family_units));

-- ---------------------------------------------------------------------
-- Main application table: only codes and numbers (respondent_id is the
	-- one text column). One row per CSV row.
-- ---------------------------------------------------------------------
-- Foreign keys are added AFTER the bulk insert (see below). Checking 16 foreign keys
-- on every inserted row is slow and can hit the server's statement timeout.
CREATE TABLE application (
	sequence_number            integer  PRIMARY KEY,
	as_of_year                 smallint NOT NULL,
	respondent_id              varchar(10) NOT NULL,
	agency_code                smallint NOT NULL,
	loan_type                  smallint NOT NULL,
	property_type              smallint NOT NULL,
	loan_purpose               smallint NOT NULL,
	owner_occupancy            smallint NOT NULL,
	loan_amount_000s           integer,
	preapproval                smallint NOT NULL,
	action_taken               smallint NOT NULL,
	location_id                integer  NOT NULL,
	applicant_ethnicity        smallint NOT NULL,
	co_applicant_ethnicity     smallint NOT NULL,
	applicant_sex              smallint NOT NULL,
	co_applicant_sex           smallint NOT NULL,
	applicant_income_000s      integer,
	purchaser_type             smallint NOT NULL,
	rate_spread                numeric(4,2),
	hoepa_status               smallint NOT NULL,
	lien_status                smallint NOT NULL,
	edit_status                smallint,
	application_date_indicator smallint
);

ANALYZE hmda_prelim;
ANALYZE location;

INSERT INTO application
SELECT p.sequence_number, p.as_of_year, p.respondent_id, p.agency_code, p.loan_type,
p.property_type, p.loan_purpose, p.owner_occupancy, p.loan_amount_000s,
p.preapproval, p.action_taken, l.location_id,
p.applicant_ethnicity, p.co_applicant_ethnicity, p.applicant_sex, p.co_applicant_sex,
p.applicant_income_000s, p.purchaser_type, p.rate_spread, p.hoepa_status,
p.lien_status, p.edit_status, p.application_date_indicator
FROM hmda_prelim p
JOIN location l
ON location_key(p.county_code, p.msamd, p.state_code, p.census_tract_number, p.population,
	p.minority_population, p.hud_median_family_income, p.tract_to_msamd_income,
	p.number_of_owner_occupied_units, p.number_of_1_to_4_family_units)
= location_key(l.county_code, l.msamd, l.state_code, l.census_tract_number, l.population,
	l.minority_population, l.hud_median_family_income, l.tract_to_msamd_income,
	l.number_of_owner_occupied_units, l.number_of_1_to_4_family_units);

-- Foreign keys for application (added after the bulk load; one fast check each).
ALTER TABLE application ADD CONSTRAINT application_agency_code_fkey FOREIGN KEY (agency_code) REFERENCES agency(agency_code);
ALTER TABLE application ADD CONSTRAINT application_loan_type_fkey FOREIGN KEY (loan_type) REFERENCES loan_type(loan_type);
ALTER TABLE application ADD CONSTRAINT application_property_type_fkey FOREIGN KEY (property_type) REFERENCES property_type(property_type);
ALTER TABLE application ADD CONSTRAINT application_loan_purpose_fkey FOREIGN KEY (loan_purpose) REFERENCES loan_purpose(loan_purpose);
ALTER TABLE application ADD CONSTRAINT application_owner_occupancy_fkey FOREIGN KEY (owner_occupancy) REFERENCES owner_occupancy(owner_occupancy);
ALTER TABLE application ADD CONSTRAINT application_preapproval_fkey FOREIGN KEY (preapproval) REFERENCES preapproval(preapproval);
ALTER TABLE application ADD CONSTRAINT application_action_taken_fkey FOREIGN KEY (action_taken) REFERENCES action_taken(action_taken);
ALTER TABLE application ADD CONSTRAINT application_location_id_fkey FOREIGN KEY (location_id) REFERENCES location(location_id);
ALTER TABLE application ADD CONSTRAINT application_applicant_ethnicity_fkey FOREIGN KEY (applicant_ethnicity) REFERENCES ethnicity(ethnicity);
ALTER TABLE application ADD CONSTRAINT application_co_applicant_ethnicity_fkey FOREIGN KEY (co_applicant_ethnicity) REFERENCES ethnicity(ethnicity);
ALTER TABLE application ADD CONSTRAINT application_applicant_sex_fkey FOREIGN KEY (applicant_sex) REFERENCES sex(sex);
ALTER TABLE application ADD CONSTRAINT application_co_applicant_sex_fkey FOREIGN KEY (co_applicant_sex) REFERENCES sex(sex);
ALTER TABLE application ADD CONSTRAINT application_purchaser_type_fkey FOREIGN KEY (purchaser_type) REFERENCES purchaser_type(purchaser_type);
ALTER TABLE application ADD CONSTRAINT application_hoepa_status_fkey FOREIGN KEY (hoepa_status) REFERENCES hoepa_status(hoepa_status);
ALTER TABLE application ADD CONSTRAINT application_lien_status_fkey FOREIGN KEY (lien_status) REFERENCES lien_status(lien_status);
ALTER TABLE application ADD CONSTRAINT application_edit_status_fkey FOREIGN KEY (edit_status) REFERENCES edit_status(edit_status);

-- ---------------------------------------------------------------------
-- STEP 3: first normal form. Repeating columns become join tables.
-- race_number / denial_number say which column (1..5 / 1..3) the row came
-- from. Only non-NULL values get a row.
-- These are associative entities: the two foreign keys (application + code) are
-- the primary key, and the slot number is a second candidate key (UNIQUE).
-- No application repeats a race or denial reason in the CSV, so both keys hold.
-- ---------------------------------------------------------------------
CREATE TABLE applicant_race (
	sequence_number integer  NOT NULL,
	race_number     smallint NOT NULL CHECK (race_number BETWEEN 1 AND 5),
	race            smallint NOT NULL,
	PRIMARY KEY (sequence_number, race),
	UNIQUE (sequence_number, race_number)
);
CREATE TABLE co_applicant_race (
	sequence_number integer  NOT NULL,
	race_number     smallint NOT NULL CHECK (race_number BETWEEN 1 AND 5),
	race            smallint NOT NULL,
	PRIMARY KEY (sequence_number, race),
	UNIQUE (sequence_number, race_number)
);
CREATE TABLE denial (
	sequence_number integer  NOT NULL,
	denial_number   smallint NOT NULL CHECK (denial_number BETWEEN 1 AND 3),
	denial_reason   smallint NOT NULL,
	PRIMARY KEY (sequence_number, denial_reason),
	UNIQUE (sequence_number, denial_number)
);

INSERT INTO applicant_race (sequence_number, race_number, race)
SELECT sequence_number, 1, applicant_race_1 FROM hmda_prelim WHERE applicant_race_1 IS NOT NULL
UNION ALL SELECT sequence_number, 2, applicant_race_2 FROM hmda_prelim WHERE applicant_race_2 IS NOT NULL
UNION ALL SELECT sequence_number, 3, applicant_race_3 FROM hmda_prelim WHERE applicant_race_3 IS NOT NULL
UNION ALL SELECT sequence_number, 4, applicant_race_4 FROM hmda_prelim WHERE applicant_race_4 IS NOT NULL
UNION ALL SELECT sequence_number, 5, applicant_race_5 FROM hmda_prelim WHERE applicant_race_5 IS NOT NULL;

INSERT INTO co_applicant_race (sequence_number, race_number, race)
SELECT sequence_number, 1, co_applicant_race_1 FROM hmda_prelim WHERE co_applicant_race_1 IS NOT NULL
UNION ALL SELECT sequence_number, 2, co_applicant_race_2 FROM hmda_prelim WHERE co_applicant_race_2 IS NOT NULL
UNION ALL SELECT sequence_number, 3, co_applicant_race_3 FROM hmda_prelim WHERE co_applicant_race_3 IS NOT NULL
UNION ALL SELECT sequence_number, 4, co_applicant_race_4 FROM hmda_prelim WHERE co_applicant_race_4 IS NOT NULL
UNION ALL SELECT sequence_number, 5, co_applicant_race_5 FROM hmda_prelim WHERE co_applicant_race_5 IS NOT NULL;

INSERT INTO denial (sequence_number, denial_number, denial_reason)
SELECT sequence_number, 1, denial_reason_1 FROM hmda_prelim WHERE denial_reason_1 IS NOT NULL
UNION ALL SELECT sequence_number, 2, denial_reason_2 FROM hmda_prelim WHERE denial_reason_2 IS NOT NULL
UNION ALL SELECT sequence_number, 3, denial_reason_3 FROM hmda_prelim WHERE denial_reason_3 IS NOT NULL;

-- Foreign keys for the join tables (added after the bulk load).
ALTER TABLE applicant_race    ADD CONSTRAINT applicant_race_sequence_number_fkey    FOREIGN KEY (sequence_number) REFERENCES application(sequence_number);
ALTER TABLE applicant_race    ADD CONSTRAINT applicant_race_race_fkey               FOREIGN KEY (race)            REFERENCES race(race);
ALTER TABLE co_applicant_race ADD CONSTRAINT co_applicant_race_sequence_number_fkey FOREIGN KEY (sequence_number) REFERENCES application(sequence_number);
ALTER TABLE co_applicant_race ADD CONSTRAINT co_applicant_race_race_fkey            FOREIGN KEY (race)            REFERENCES race(race);
ALTER TABLE denial            ADD CONSTRAINT denial_sequence_number_fkey            FOREIGN KEY (sequence_number) REFERENCES application(sequence_number);
ALTER TABLE denial            ADD CONSTRAINT denial_denial_reason_fkey              FOREIGN KEY (denial_reason)   REFERENCES denial_reason(denial_reason);

-- ---------------------------------------------------------------------
-- Sanity checks (all rows should be accounted for)
-- ---------------------------------------------------------------------
SELECT (SELECT count(*) FROM hmda_prelim) AS prelim_rows,
(SELECT count(*) FROM application) AS application_rows,
(SELECT count(*) FROM location)    AS locations,
(SELECT count(*) FROM applicant_race)    AS applicant_race_rows,
(SELECT count(*) FROM co_applicant_race) AS co_applicant_race_rows,
(SELECT count(*) FROM denial)            AS denial_rows;
