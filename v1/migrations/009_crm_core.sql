-- 009_crm_core.sql -- the CRM's foundation: settings, team, contacts (the one lead table),
-- channel handles, the activity timeline, notifications.
--
-- Conventions for every CRM table (009 onwards), so tenancy is structural in the database
-- as well as in the code (crm/repo.py):
--   * business_id NOT NULL, cascading from businesses, and UNIQUE (business_id, id);
--   * children reference parents through (business_id, parent_id), so a row can never point
--     at another business's row, even when handed a forged id;
--   * no CHECK constraints on status-like text columns: adding a value later would mean
--     dropping a constraint, and this database only ever takes additive changes;
--   * row level security ON with no policies. The app connects as the table owner, which
--     bypasses it; Supabase's public anon/authenticated roles see nothing through its REST API.

CREATE TABLE IF NOT EXISTS business_settings (
    id           text        PRIMARY KEY,          -- equals business_id: one row per business
    business_id  text        NOT NULL UNIQUE REFERENCES businesses(id) ON DELETE CASCADE,
    public_slug  text        UNIQUE,               -- /c/<slug>, /l/<slug>: public pages
    settings     jsonb       NOT NULL DEFAULT '{}'::jsonb,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id)
);

CREATE TABLE IF NOT EXISTS team_members (
    id           text        PRIMARY KEY,
    business_id  text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    name         text        NOT NULL,
    role         text        NOT NULL DEFAULT 'staff',  -- owner|manager|sales_agent|property_manager|staff
    email        text,
    phone_e164   text,
    hours        jsonb,
    active       boolean     NOT NULL DEFAULT true,
    is_sample    boolean     NOT NULL DEFAULT false,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id)
);

-- One lead table for every kind of business: `source` is first touch, `vertical` the kind of
-- business it came to, `stage` where it is in the pipeline, `classification` the latest call
-- or conversation's verdict (highly_probable | needs_follow_up | rejected | unclassified).
CREATE TABLE IF NOT EXISTS contacts (
    id                 text        PRIMARY KEY,
    business_id        text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    name               text,
    phone_e164         text,
    email              text,
    source             text        NOT NULL DEFAULT 'manual',
    source_ref         jsonb       NOT NULL DEFAULT '{}'::jsonb,   -- post, page, utm, gclid
    vertical           text,
    stage              text        NOT NULL DEFAULT 'new',
    classification     text        NOT NULL DEFAULT 'unclassified',
    interest           jsonb       NOT NULL DEFAULT '{}'::jsonb,   -- what they're after
    language           text,
    owner_member_id    text,
    marketing_consent  boolean     NOT NULL DEFAULT false,
    consent_source     text,
    consent_at         timestamptz,
    opted_out_at       timestamptz,
    tags               text[]      NOT NULL DEFAULT '{}',
    value_estimate     numeric(12,2),
    won_value          numeric(12,2),
    notes              text,
    last_activity_at   timestamptz NOT NULL DEFAULT now(),
    is_sample          boolean     NOT NULL DEFAULT false,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    FOREIGN KEY (business_id, owner_member_id) REFERENCES team_members (business_id, id)
        ON DELETE SET NULL (owner_member_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS contacts_phone_uq ON contacts (business_id, phone_e164)
    WHERE phone_e164 IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS contacts_email_uq ON contacts (business_id, lower(email))
    WHERE email IS NOT NULL;
CREATE INDEX IF NOT EXISTS contacts_recent_idx ON contacts (business_id, last_activity_at DESC);
CREATE INDEX IF NOT EXISTS contacts_stage_idx ON contacts (business_id, stage);

-- How a person is known on each channel: an Instagram user id, a WhatsApp number, a web
-- chat visitor. Unique per business and channel, so the same DM always finds the same contact.
CREATE TABLE IF NOT EXISTS contact_handles (
    id            text        PRIMARY KEY,
    business_id   text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    contact_id    text        NOT NULL,
    channel       text        NOT NULL,
    external_id   text        NOT NULL,
    display_name  text,
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    UNIQUE (business_id, channel, external_id),
    FOREIGN KEY (business_id, contact_id) REFERENCES contacts (business_id, id) ON DELETE CASCADE
);

-- The timeline: every message, call, booking, stage change and note, newest first.
CREATE TABLE IF NOT EXISTS activities (
    id           text        PRIMARY KEY,
    business_id  text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    contact_id   text,
    kind         text        NOT NULL,
    actor        text        NOT NULL DEFAULT 'system',   -- system|ai|staff|customer
    ref_type     text,
    ref_id       text,
    summary      text        NOT NULL,
    payload      jsonb       NOT NULL DEFAULT '{}'::jsonb,
    at           timestamptz NOT NULL DEFAULT now(),
    is_sample    boolean     NOT NULL DEFAULT false,
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    FOREIGN KEY (business_id, contact_id) REFERENCES contacts (business_id, id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS activities_contact_idx ON activities (business_id, contact_id, at DESC);
CREATE INDEX IF NOT EXISTS activities_recent_idx ON activities (business_id, at DESC);

CREATE TABLE IF NOT EXISTS notifications (
    id           text        PRIMARY KEY,
    business_id  text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    kind         text        NOT NULL,
    title        text        NOT NULL,
    body         text,
    ref_type     text,
    ref_id       text,
    contact_id   text,
    read_at      timestamptz,
    is_sample    boolean     NOT NULL DEFAULT false,
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id)
);
CREATE INDEX IF NOT EXISTS notifications_unread_idx ON notifications (business_id, read_at, created_at DESC);

ALTER TABLE business_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE team_members      ENABLE ROW LEVEL SECURITY;
ALTER TABLE contacts          ENABLE ROW LEVEL SECURITY;
ALTER TABLE contact_handles   ENABLE ROW LEVEL SECURITY;
ALTER TABLE activities        ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications     ENABLE ROW LEVEL SECURITY;
