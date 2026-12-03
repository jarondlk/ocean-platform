-- Removal of the research controller's database login, as run on 2026-12-03.
-- Cloud SQL Studio, instance ocean-v1-beta-sql, database ocean_v1_beta, signed in as postgres
-- (its password is in the Secret Manager secret ocean-v1-beta-bootstrap-database).
-- Outcome: all checks as expected, then
--   gcloud sql users delete ocean_v1_research_controller --instance=ocean-v1-beta-sql --project=ocean-v1-beta-20261101
-- succeeded. Kept as a record and as the pattern for removing another login.
--
-- Lesson: information_schema.role_table_grants only lists rights the current user is involved
-- in, so it is not a valid "nothing left" check. Query A reads the ACLs directly.

-- 1. Must all be 0: the login owns nothing and nobody is connected as it.
SELECT 'tables/views/sequences' AS kind, count(*) FROM pg_class c JOIN pg_roles r ON r.oid = c.relowner WHERE r.rolname = 'ocean_v1_research_controller'
UNION ALL SELECT 'functions', count(*) FROM pg_proc p JOIN pg_roles r ON r.oid = p.proowner WHERE r.rolname = 'ocean_v1_research_controller'
UNION ALL SELECT 'types', count(*) FROM pg_type t JOIN pg_roles r ON r.oid = t.typowner WHERE r.rolname = 'ocean_v1_research_controller'
UNION ALL SELECT 'schemas', count(*) FROM pg_namespace n JOIN pg_roles r ON r.oid = n.nspowner WHERE r.rolname = 'ocean_v1_research_controller'
UNION ALL SELECT 'open connections', count(*) FROM pg_stat_activity WHERE usename = 'ocean_v1_research_controller';

-- 2. Remove rights postgres can revoke directly (it was not a member of the role, so borrow it).
GRANT ocean_v1_research_controller TO postgres;
DROP OWNED BY ocean_v1_research_controller;
REVOKE ocean_v1_research_controller FROM postgres;

-- A. Where rights remain. Run before and after step 3; afterwards it must return no rows.
SELECT kind, owner, count(*) FROM (
  SELECT 'table/seq' AS kind, pg_get_userbyid(relowner) AS owner FROM pg_class WHERE relacl::text LIKE '%ocean_v1_research_controller=%'
  UNION ALL SELECT 'column', pg_get_userbyid(c.relowner) FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid WHERE a.attacl::text LIKE '%ocean_v1_research_controller=%'
  UNION ALL SELECT 'function', pg_get_userbyid(proowner) FROM pg_proc WHERE proacl::text LIKE '%ocean_v1_research_controller=%'
  UNION ALL SELECT 'schema', pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspacl::text LIKE '%ocean_v1_research_controller=%'
  UNION ALL SELECT 'database', pg_get_userbyid(datdba) FROM pg_database WHERE datacl::text LIKE '%ocean_v1_research_controller=%'
  UNION ALL SELECT 'default', pg_get_userbyid(defaclrole) FROM pg_default_acl WHERE defaclacl::text LIKE '%ocean_v1_research_controller=%'
) x GROUP BY 1, 2 ORDER BY 1, 2;

-- 3. The remaining rights were granted by the migrator, so revoke them as the migrator.
GRANT ocean_v1_migrator TO postgres;
SET ROLE ocean_v1_migrator;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM ocean_v1_research_controller;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM ocean_v1_research_controller;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM ocean_v1_research_controller;
REVOKE ALL ON SCHEMA public FROM ocean_v1_research_controller;
REVOKE ALL ON DATABASE ocean_v1_beta FROM ocean_v1_research_controller;
RESET ROLE;
REVOKE ocean_v1_migrator FROM postgres;
