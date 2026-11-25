-- 002_channel_connections.sql: linked social accounts (FIGG-4). One row per business and
-- platform; Instagram only so far. Zernio holds the permission Instagram gives; we keep
-- which account is linked and how linking went.
--
-- Carried over from the old branch's migrations/011 (channel_connections), with only the
-- columns linking needs. Later features add theirs in their own migrations.
--
-- In the figgo schema, like every FIGGO table (see db.py): the prototype has its own
-- channel_connections in public, with other columns.
-- No IF NOT EXISTS, on purpose: if a table of this name is already there (the prototype's,
-- with other columns), this fails loudly instead of silently keeping the wrong one.

CREATE TABLE figgo.channel_connections (
    business_id        uuid        NOT NULL REFERENCES figgo.businesses (id) ON DELETE CASCADE,
    platform           text        NOT NULL,      -- instagram
    status             text        NOT NULL
        CHECK (status IN ('not_linked', 'pending', 'connected', 'error', 'disconnected')),
    zernio_profile_id  text,                      -- this business's folder at Zernio
    zernio_account_id  text,                      -- the linked account, to post and to disconnect
    handle             text,                      -- the @handle, without the @
    last_error         text,                      -- why the last try failed, for the customer
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (business_id, platform)
);

-- Row-level security on, with no policies: Supabase's public API can neither read nor
-- write this table. Only our server can, through DATABASE_URL.
ALTER TABLE figgo.channel_connections ENABLE ROW LEVEL SECURITY;
