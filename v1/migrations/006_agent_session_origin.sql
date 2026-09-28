-- 006_agent_session_origin.sql -- a session's origin ("customer" or "baseline") has to
-- survive a restart/second-worker load the same as everything else in session_store.py,
-- or a resumed baseline session could save its next campaign tagged "customer" by mistake.

ALTER TABLE agent_sessions ADD COLUMN IF NOT EXISTS origin text NOT NULL DEFAULT 'customer';
