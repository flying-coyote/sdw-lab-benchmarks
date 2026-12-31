CREATE SCHEMA IF NOT EXISTS polaris_schema AUTHORIZATION polaris;
ALTER ROLE polaris SET search_path TO polaris_schema, public;
