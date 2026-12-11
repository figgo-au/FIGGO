-- 015_campaigns.sql: campaigns planned in a chat with FIGGO (the Campaigns screen,
-- 11 Dec 2026).
--
-- Additive only: one new table. Code already deployed never reads it.
--
-- One row per campaign, holding its own conversation (like agent_sessions, but about the
-- whole business rather than one product):
--   platforms    the places the owner chose to post to for this campaign
--   product_ids  the listings the owner allowed the planner to use; NULL means all of them.
--                No foreign key (an array can't have one): a listing deleted later is
--                simply skipped.
--   plan         the latest plan the planner saved (agent/campaign/tools.py): the days, and
--                for each post its format, places, listings, caption and the prompt for
--                its picture or reel. NULL until one is saved.
--   photos       photos the owner added in the chat when the planner asked for one:
--                [{id, path, width, height, note}], files in figgo-files.
--   messages     the conversation in OpenAI's format, without the system prompt
--   turn_started_at  set while a turn runs: one turn at a time (agent/campaign/store.py)
--   status       planning (no plan yet) or planned. Later steps add their own; no CHECK,
--                as for posts.status, so a new status never needs a destructive migration.

CREATE TABLE figgo.campaigns (
    id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id      uuid        NOT NULL REFERENCES figgo.businesses (id) ON DELETE CASCADE,
    started_by       uuid,
    title            text        NOT NULL DEFAULT '',
    status           text        NOT NULL DEFAULT 'planning',
    platforms        text[]      NOT NULL DEFAULT '{}',
    product_ids      uuid[],
    plan             jsonb       CHECK (plan IS NULL OR jsonb_typeof(plan) = 'object'),
    photos           jsonb       NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(photos) = 'array'),
    messages         jsonb       NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(messages) = 'array'),
    usage            jsonb       NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(usage) = 'object'),
    model            text,
    turn_started_at  timestamptz,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id)
);

CREATE INDEX campaigns_business_idx ON figgo.campaigns (business_id, updated_at DESC);

ALTER TABLE figgo.campaigns ENABLE ROW LEVEL SECURITY;
