-- 015_rls_on_original_tables.sql -- close Supabase's public API on the tables from 001-008.
--
-- Found 13 Oct: these tables had row-level security off, and Supabase grants its public
-- roles (anon, authenticated) select, insert, update and delete on everything in public.
-- So anyone holding the project URL and the public (anon) key could read every business,
-- user, post, campaign and campaign chat through /rest/v1, and write to them -- for example
-- add a "scheduled" post that the scheduler would then publish.
--
-- Same treatment as the CRM tables (009-014): RLS on, no policies. Supabase's public roles
-- then see no rows and can change none. The app connects as the tables' owner (postgres),
-- which RLS does not apply to, so nothing the app or the scheduler does changes. Checked
-- before committing, in a transaction that was rolled back: owner sees every row; anon sees
-- 0 and its insert is refused.
--
-- Changes a table setting rather than adding a table or column, so it is an exception to
-- "additive only": it deletes nothing, and each line is undone by DISABLE ROW LEVEL SECURITY.
-- ENABLE is idempotent, so a second run is harmless.

-- Don't queue behind the scheduler's locks for long: fail and leave everything as it was,
-- and the next start tries again.
SET LOCAL lock_timeout = '10s';

ALTER TABLE businesses        ENABLE ROW LEVEL SECURITY;
ALTER TABLE users             ENABLE ROW LEVEL SECURITY;
ALTER TABLE campaigns         ENABLE ROW LEVEL SECURITY;
ALTER TABLE posts             ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_sessions    ENABLE ROW LEVEL SECURITY;
ALTER TABLE usage_ledger      ENABLE ROW LEVEL SECURITY;
ALTER TABLE schema_migrations ENABLE ROW LEVEL SECURITY;
