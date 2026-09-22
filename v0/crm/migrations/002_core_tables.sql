-- 002_core_tables.sql — contacts and calls, the durable CRM core.
-- Tasks: Backend-1 (KAN-4) · Backend-2 (KAN-5) · Backend-4 (KAN-7) · Backend-5 (KAN-6)
--
-- Applied automatically on startup by `crm/db.py`, or by hand:
--     psql "$DATABASE_URL" -f crm/migrations/002_core_tables.sql
--
-- LISTINGS ARE DELIBERATELY NOT A TABLE YET.
--   Backend-3 moves them out of `crm/listings.py`. Until then that module stays the
--   single source feeding the AI's system prompt, and calls reference listing ids as
--   plain text with no foreign key. The GIN index below still makes "which calls
--   mentioned this listing" fast. Add the FK when Backend-3 lands.

CREATE TABLE IF NOT EXISTS contacts (
    id          text PRIMARY KEY,
    name        text,
    phone       text,
    email       text,
    first_seen  timestamptz NOT NULL DEFAULT now(),
    last_seen   timestamptz NOT NULL DEFAULT now(),
    agency_id   text
);

-- Phone is the stable identifier for a caller, so lookup by number has to be quick.
-- Deliberately not UNIQUE: plenty of callers never give a number, and several rows
-- may legitimately hold NULL.
CREATE INDEX IF NOT EXISTS contacts_phone_idx  ON contacts (phone) WHERE phone IS NOT NULL;
CREATE INDEX IF NOT EXISTS contacts_agency_idx ON contacts (agency_id);

CREATE TABLE IF NOT EXISTS calls (
    id              text PRIMARY KEY,
    call_id         text NOT NULL,
    contact_id      text REFERENCES contacts (id) ON DELETE SET NULL,
    listing_ids     text[]      NOT NULL DEFAULT '{}',
    direction       text        NOT NULL DEFAULT 'incoming',
    at              timestamptz NOT NULL DEFAULT now(),
    classification  text        NOT NULL DEFAULT 'unclassified',
    summary         text        NOT NULL DEFAULT '',
    report          jsonb,
    agency_id       text
);

-- The listing timeline reads newest-first; the GIN index serves the array containment
-- query behind "every call that mentioned this listing".
CREATE INDEX IF NOT EXISTS calls_at_idx      ON calls (at DESC);
CREATE INDEX IF NOT EXISTS calls_contact_idx ON calls (contact_id);
CREATE INDEX IF NOT EXISTS calls_listing_idx ON calls USING gin (listing_ids);
