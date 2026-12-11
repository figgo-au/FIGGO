-- 014_business_profiles.sql: what the owner tells FIGGO about their business, beyond its name
-- and kind: the "About your business" section (11 Dec 2026). Asked once the business is set
-- up (/setup), editable later in Settings, and read by the campaign planner.
--
-- Additive only: one new table. Code already deployed never reads it.
--
-- One row per business, made the first time the owner saves it. Every field may be empty:
-- the owner can skip it. The logo is a PNG in figgo-files (<business>/brand/logo-<id>.png);
-- only its path is kept here.

CREATE TABLE figgo.business_profiles (
    business_id  uuid        PRIMARY KEY REFERENCES figgo.businesses (id) ON DELETE CASCADE,
    about        text        NOT NULL DEFAULT '' CHECK (length(about) <= 1000),
    website      text        NOT NULL DEFAULT '' CHECK (length(website) <= 200),
    phone        text        NOT NULL DEFAULT '' CHECK (length(phone) <= 40),
    address      text        NOT NULL DEFAULT '' CHECK (length(address) <= 200),
    audience     text        NOT NULL DEFAULT '' CHECK (length(audience) <= 300),
    tone         text        NOT NULL DEFAULT '',     -- friendly, premium... (business_profile.py)
    colours      text[]      NOT NULL DEFAULT '{}',   -- up to 3, as #rrggbb
    logo_path    text,                                -- in figgo-files, or NULL for none
    updated_at   timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE figgo.business_profiles ENABLE ROW LEVEL SECURITY;
