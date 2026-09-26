-- 001_core.sql -- businesses, users, campaigns, posts.
--
-- Shapes follow v1/contracts.py. Two things are deliberate:
--
--   * posts.business_id is denormalised from its campaign. A tenant-scoped query then
--     never has to join to find an owner, so the filter cannot be forgotten -- and a
--     forgotten filter shows one customer another customer's content.
--   * campaigns.post_ids is NOT stored. Posts carry campaign_id, so the list is derived.
--     Storing both invites them to disagree.

CREATE TABLE IF NOT EXISTS businesses (
    id                text        PRIMARY KEY,
    name              text        NOT NULL,
    industry          text,
    suburb            text,
    state             text,
    country           text        NOT NULL DEFAULT 'Australia',
    timezone          text        NOT NULL DEFAULT 'Australia/Sydney',
    areas_served      jsonb       NOT NULL DEFAULT '[]'::jsonb,
    phone             text,
    website           text,
    instagram_handle  text,
    team              jsonb       NOT NULL DEFAULT '[]'::jsonb,
    brand_voice       text,
    avoid             jsonb       NOT NULL DEFAULT '[]'::jsonb,
    is_demo           boolean     NOT NULL DEFAULT false,
    created_at        timestamptz NOT NULL DEFAULT now()
);

-- id matches Supabase auth.users.id, so the JWT's subject maps straight to a business.
CREATE TABLE IF NOT EXISTS users (
    id           uuid        PRIMARY KEY,
    business_id  text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    email        text        NOT NULL UNIQUE,
    role         text        NOT NULL DEFAULT 'owner',
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS users_business_idx ON users (business_id);

CREATE TABLE IF NOT EXISTS campaigns (
    id             text        PRIMARY KEY,
    business_id    text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    campaign_type  text        NOT NULL,
    title          text        NOT NULL,
    goal           text,
    summary        text,
    prompt         text,
    created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS campaigns_business_idx ON campaigns (business_id, created_at DESC);

CREATE TABLE IF NOT EXISTS posts (
    id                    text        PRIMARY KEY,
    business_id           text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    campaign_id           text        NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    day                   integer     NOT NULL,
    scheduled_at          timestamptz NOT NULL,   -- UTC. Never local.
    timezone              text        NOT NULL,   -- IANA name, for display only
    angle                 text,
    platforms             text[]      NOT NULL DEFAULT '{}',
    instagram_caption     text,
    facebook_post         text,
    google_business_post  text,
    hashtags              text[]      NOT NULL DEFAULT '{}',
    image_headline        text,
    image_brief           text,
    rationale             text,
    media_path            text,
    status                text        NOT NULL,
    attempts              integer     NOT NULL DEFAULT 0,
    results               jsonb       NOT NULL DEFAULT '{}'::jsonb,
    error                 text
);

CREATE INDEX IF NOT EXISTS posts_business_idx ON posts (business_id);
CREATE INDEX IF NOT EXISTS posts_campaign_idx ON posts (campaign_id, day);

-- The worker's sweep: everything due, across every business.
CREATE INDEX IF NOT EXISTS posts_due_idx ON posts (status, scheduled_at);
