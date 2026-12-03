-- Remove the research controller's grants so its login can be deleted.
-- Run in Cloud SQL Studio on ocean-v1-beta-sql, database ocean_v1_beta, signed in as postgres.
-- Prepared 2026-12-03. The research controller service, its account and its secret are already gone.

-- 1. Must return 0 rows. If not, stop: the login owns objects and they need a new owner first.
SELECT c.relname, c.relkind
FROM pg_class c JOIN pg_roles r ON r.oid = c.relowner
WHERE r.rolname = 'ocean_v1_research_controller';

-- 2. Must return 0 rows: nobody is connected as this login.
SELECT pid, usename, application_name FROM pg_stat_activity
WHERE usename = 'ocean_v1_research_controller';

-- 3. Revoke every privilege held by the login in this database (owns nothing, so nothing is dropped).
GRANT ocean_v1_research_controller TO postgres;
DROP OWNED BY ocean_v1_research_controller;
REVOKE ocean_v1_research_controller FROM postgres;

-- 4. Must return 0: no table privileges remain.
SELECT count(*) FROM information_schema.role_table_grants
WHERE grantee = 'ocean_v1_research_controller';

-- Then delete the login itself (CLI):
--   gcloud sql users delete ocean_v1_research_controller --instance=ocean-v1-beta-sql --project=ocean-v1-beta-20261101
