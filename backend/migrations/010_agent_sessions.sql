-- 010_agent_sessions.sql: the campaign agent's conversations (agent plan, step A1,
-- 2 Dec 2026).
--
-- Additive only: one new table. Code already deployed never reads it.
--
-- agent_sessions: one per conversation, about one product of one business. `messages` is
--   the conversation in OpenAI's Chat Completions format (the owner's messages, the agent's
--   replies and tool calls, the tools' results), without the system prompt, which is added
--   fresh on every turn. It is saved after every turn, so a restart, or the next request
--   landing on another server instance, carries on where it left off.
--   turn_started_at is set while a turn runs: one turn at a time per conversation, so two
--   tabs can't write over each other (agent/sessions.py, begin_turn).
--
-- Separation between businesses is enforced by the database too: a session's product must
-- be the same business's ((business_id, product_id) -> products (business_id, id)).

CREATE TABLE figgo.agent_sessions (
    id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id      uuid        NOT NULL REFERENCES figgo.businesses (id) ON DELETE CASCADE,
    product_id       uuid        NOT NULL,
    started_by       uuid,                          -- the person who started it
    messages         jsonb       NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(messages) = 'array'),
    -- tokens used so far: {"input_tokens", "output_tokens", "calls"}
    usage            jsonb       NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(usage) = 'object'),
    model            text,                          -- the chat model of the latest turn
    turn_started_at  timestamptz,                   -- set while a turn runs
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    FOREIGN KEY (business_id, product_id) REFERENCES figgo.products (business_id, id)
        ON DELETE CASCADE
);

CREATE INDEX agent_sessions_product_idx ON figgo.agent_sessions (business_id, product_id, updated_at DESC);

ALTER TABLE figgo.agent_sessions ENABLE ROW LEVEL SECURITY;
