-- 002_agent_sessions.sql -- chat sessions, persisted so a restart or a second worker
-- never loses or splits a conversation in progress.
--
-- messages is the raw turn history Claude needs sent back unchanged, thinking blocks
-- included -- see session_store.py for why that's safe to round-trip through jsonb.

CREATE TABLE IF NOT EXISTS agent_sessions (
    id            text        PRIMARY KEY,
    business_id   text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    campaign_id   text,
    prompt        text        NOT NULL DEFAULT '',
    source_texts  jsonb       NOT NULL DEFAULT '[]'::jsonb,
    messages      jsonb       NOT NULL DEFAULT '[]'::jsonb,
    usage         jsonb       NOT NULL DEFAULT '{}'::jsonb,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS agent_sessions_business_idx ON agent_sessions (business_id);
