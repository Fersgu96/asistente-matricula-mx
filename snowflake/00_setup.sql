-- One-time setup for the project. Run it in a Snowsight worksheet as ACCOUNTADMIN.
-- Creates a small warehouse, a database with two schemas, and a role with only the
-- permissions the project needs (least privilege), granted to your user.

USE ROLE ACCOUNTADMIN;

-- Compute: the smallest size, and it pauses after 60 s idle so the trial credits last
CREATE WAREHOUSE IF NOT EXISTS ANUIES_WH
  WAREHOUSE_SIZE = 'XSMALL' AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE;

-- Storage: RAW = files as they arrive; ANALYTICS = models built by dbt
CREATE DATABASE IF NOT EXISTS ANUIES;
CREATE SCHEMA IF NOT EXISTS ANUIES.RAW;
CREATE SCHEMA IF NOT EXISTS ANUIES.ANALYTICS;

-- A role for the project, instead of working as ACCOUNTADMIN
CREATE ROLE IF NOT EXISTS ANUIES_DEV;
GRANT USAGE, OPERATE ON WAREHOUSE ANUIES_WH TO ROLE ANUIES_DEV;
GRANT USAGE ON DATABASE ANUIES TO ROLE ANUIES_DEV;
GRANT ALL ON SCHEMA ANUIES.RAW TO ROLE ANUIES_DEV;
GRANT ALL ON SCHEMA ANUIES.ANALYTICS TO ROLE ANUIES_DEV;
GRANT CREATE SCHEMA ON DATABASE ANUIES TO ROLE ANUIES_DEV;  -- dbt creates schemas for tests
-- Quoted, so user names with a dot (fer.sgu96) aren't read as schema.object
SET MI_USUARIO = '"' || CURRENT_USER() || '"';
GRANT ROLE ANUIES_DEV TO USER IDENTIFIER($MI_USUARIO);

-- Show your account identifier and user name: you'll need both for the .env file
SELECT CURRENT_ORGANIZATION_NAME() || '-' || CURRENT_ACCOUNT_NAME() AS SNOWFLAKE_ACCOUNT,
       CURRENT_USER() AS SNOWFLAKE_USER;
