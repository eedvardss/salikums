-- Who may do what in the database. Run by install.sh and restore-db.sh, as often as you like.
-- "atlas" owns the tables and is used by the refresh, with a password. The other three have no password:
-- PostgreSQL lets a system user in only as the role of the same name, and only from this server.
\set ON_ERROR_STOP on
DO $$
DECLARE name text;
BEGIN
  FOREACH name IN ARRAY ARRAY['atlas', 'salikums', 'salikums-backup', 'salikums-sync'] LOOP
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = name) THEN EXECUTE format('CREATE ROLE %I', name); END IF;
  END LOOP;
END $$;
ALTER ROLE atlas LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;

-- The API: reads, never writes.
ALTER ROLE salikums LOGIN PASSWORD NULL;
ALTER ROLE salikums SET default_transaction_read_only = on;
GRANT pg_read_all_data TO salikums;

-- The backup: reads everything, whatever the row rules below say.
ALTER ROLE "salikums-backup" LOGIN PASSWORD NULL BYPASSRLS;
ALTER ROLE "salikums-backup" SET default_transaction_read_only = on;
GRANT pg_read_all_data TO "salikums-backup";

-- The Mac's weekly job: PVD's own licence records and nothing else.
ALTER ROLE "salikums-sync" LOGIN PASSWORD NULL;
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database()) \gexec
SELECT format('GRANT CONNECT, TEMPORARY ON DATABASE %I TO salikums, "salikums-backup", "salikums-sync"', current_database()) \gexec
SELECT to_regclass('licences') IS NOT NULL AS has_data \gset
\if :has_data
GRANT SELECT, INSERT, UPDATE, DELETE, MAINTAIN ON licences TO "salikums-sync";
GRANT SELECT, INSERT, UPDATE ON licence_sources TO "salikums-sync";
GRANT INSERT ON licence_source_snapshots TO "salikums-sync";
GRANT USAGE ON SEQUENCE licence_source_snapshots_id_seq TO "salikums-sync";
GRANT SELECT (registration_number) ON companies TO "salikums-sync";
SELECT format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t),
  format('DROP POLICY IF EXISTS everyone_reads ON %I', t),
  format('DROP POLICY IF EXISTS sync_changes_pvd ON %I', t),
  format('CREATE POLICY everyone_reads ON %I FOR SELECT USING (true)', t),
  format('CREATE POLICY sync_changes_pvd ON %I TO "salikums-sync" USING (register = ''pvd'') WITH CHECK (register = ''pvd'')', t)
FROM unnest(ARRAY['licences', 'licence_sources', 'licence_source_snapshots']) AS t \gexec
\endif
