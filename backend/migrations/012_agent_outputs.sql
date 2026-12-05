-- 012_agent_outputs.sql: the pictures and reels made from a listing request (agent plan,
-- step A5, 5 Dec 2026).
--
-- Additive only: one new table. Code already deployed never reads it.
--
-- agent_outputs: one row per piece the owner approved making (a picture or the reel), from
--   the product's listing request. It holds the ready job (the final prompt, the shape, the
--   photos: agent/makers.MakeJob as JSON), then the tool's job id while it is being made,
--   then the finished file's place in storage and what it cost.
--   status: draft (its prompt is written and shown to the owner; nothing is made until they
--   confirm), queued (waiting its turn), starting (a server is handing it to the tool),
--   working (the tool is making it), done, failed. No CHECK on the values, as for
--   posts.status, so a new status never needs a destructive migration.
--   The listing request itself goes waiting -> making -> made (listing_requests.status).
--
-- Separation between businesses is enforced by the database too: an output's product and
-- request must be the same business's.

CREATE TABLE figgo.agent_outputs (
    id             uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id    uuid          NOT NULL REFERENCES figgo.businesses (id) ON DELETE CASCADE,
    product_id     uuid          NOT NULL,
    request_id     uuid          NOT NULL,
    piece_id       text          NOT NULL,          -- "profile", "instagram-1", "reel"...
    kind           text          NOT NULL,          -- image or video
    job            jsonb         NOT NULL CHECK (jsonb_typeof(job) = 'object'),
    prompt_by      text,                            -- "ai" or "rules": who wrote the scene
    status         text          NOT NULL DEFAULT 'queued',
    maker          text,                            -- the tool: openai, runware, dryrun
    maker_job_id   text,                            -- the tool's own id for the job
    storage_path   text,                            -- the finished file, in figgo-files
    content_type   text,
    cost_usd       numeric(10, 4),                  -- what the tool reported
    estimate_usd   numeric(10, 4) NOT NULL DEFAULT 0, -- counted against the day's cap until done
    error          text,                            -- why it failed, in plain words
    started_at     timestamptz,
    created_at     timestamptz   NOT NULL DEFAULT now(),
    updated_at     timestamptz   NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    FOREIGN KEY (business_id, product_id) REFERENCES figgo.products (business_id, id)
        ON DELETE CASCADE,
    FOREIGN KEY (business_id, request_id) REFERENCES figgo.listing_requests (business_id, id)
        ON DELETE CASCADE
);

CREATE INDEX agent_outputs_request_idx ON figgo.agent_outputs (business_id, request_id);
CREATE INDEX agent_outputs_day_idx ON figgo.agent_outputs (business_id, created_at);

ALTER TABLE figgo.agent_outputs ENABLE ROW LEVEL SECURITY;
