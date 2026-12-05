-- 013_agent_credits.sql: each business's monthly credits for making pictures and reels
-- (5 Dec 2026).
--
-- Additive only: one new table. Code already deployed never reads it.
--
-- agent_credit_use: one row per picture or reel the owner chose to make. `units` is 1 for a
--   picture and the reel's length in seconds for a reel. `month` is the first day of the
--   month it counts against, in Sydney time. A piece that fails gets its credits back
--   (refunded = true).
--   Deliberately NOT linked to the product or the output: deleting a product must not give
--   its credits back, or deleting and re-adding a product would reset the month.

CREATE TABLE figgo.agent_credit_use (
    output_id    uuid        PRIMARY KEY,           -- the agent_outputs row it was spent on
    business_id  uuid        NOT NULL REFERENCES figgo.businesses (id) ON DELETE CASCADE,
    kind         text        NOT NULL CHECK (kind IN ('image', 'video')),
    units        integer     NOT NULL CHECK (units > 0),
    month        date        NOT NULL,
    refunded     boolean     NOT NULL DEFAULT false,
    created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX agent_credit_use_month_idx ON figgo.agent_credit_use (business_id, month);

ALTER TABLE figgo.agent_credit_use ENABLE ROW LEVEL SECURITY;
