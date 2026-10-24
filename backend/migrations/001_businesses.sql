-- 001_businesses.sql: businesses, and who belongs to each (Business set-up).
--
-- Everything FIGGO stores for a customer (linked accounts, products, posts) belongs to a
-- business, not to a person, so a team can share it later. For now each person belongs to
-- exactly one business, which they name the first time they log in (the /setup page).
--
-- No IF NOT EXISTS, on purpose: if a table of this name is already there (the prototype's,
-- with other columns), this fails loudly instead of silently keeping the wrong one.

CREATE TABLE businesses (
    id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    name        text        NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 100),
    category    text        NOT NULL,      -- cafes_restaurants, beauty_wellness... (businesses.py)
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE business_members (
    business_id  uuid        NOT NULL REFERENCES businesses (id) ON DELETE CASCADE,
    -- Supabase's id for the person. Deleting their account removes them from the business
    -- (Privacy Act: delete a person's data on request).
    user_id      uuid        NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
    role         text        NOT NULL DEFAULT 'owner',    -- only owners so far
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (business_id, user_id),
    UNIQUE (user_id)                                      -- one business per person, for now
);

-- Row-level security on, with no policies: Supabase's public API can neither read nor
-- write these tables. Only our server can, through DATABASE_URL.
ALTER TABLE businesses       ENABLE ROW LEVEL SECURITY;
ALTER TABLE business_members ENABLE ROW LEVEL SECURITY;
