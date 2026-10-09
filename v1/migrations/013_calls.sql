-- 013_calls.sql -- the AI on the phone: the numbers that ring through to it, and every call
-- (who, when, how long, what was said, the AI's report and verdict, any booking it made).
-- Same conventions as 009: tenant column, composite keys, RLS on, additive only.

CREATE TABLE IF NOT EXISTS phone_numbers (
    id             text        PRIMARY KEY,
    business_id    text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    e164           text        NOT NULL UNIQUE,     -- a number rings through to exactly one business
    provider       text        NOT NULL DEFAULT 'twilio',
    external_id    text,
    language       text        NOT NULL DEFAULT 'en-AU',
    voice_enabled  boolean     NOT NULL DEFAULT true,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id)
);

CREATE TABLE IF NOT EXISTS calls (
    id              text        PRIMARY KEY,
    business_id     text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    contact_id      text,
    provider        text        NOT NULL,           -- browser | twilio
    external_id     text,                           -- Twilio CallSid
    direction       text        NOT NULL DEFAULT 'inbound',
    from_e164       text,
    to_e164         text,
    status          text        NOT NULL DEFAULT 'in_progress',   -- in_progress|completed|missed|failed
    started_at      timestamptz NOT NULL DEFAULT now(),
    ended_at        timestamptz,
    duration_s      integer,
    after_hours     boolean     NOT NULL DEFAULT false,
    language        text,
    transcript      jsonb       NOT NULL DEFAULT '[]'::jsonb,     -- [{who, text, at}]
    ai_state        jsonb       NOT NULL DEFAULT '[]'::jsonb,     -- the model's own transcript, append-only
    summary         text,
    report          jsonb,
    classification  text        NOT NULL DEFAULT 'unclassified',
    recording_url   text,
    booking_id      text,
    cost_usd        numeric(10,4) NOT NULL DEFAULT 0,
    is_test         boolean     NOT NULL DEFAULT false,
    is_sample       boolean     NOT NULL DEFAULT false,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    FOREIGN KEY (business_id, contact_id) REFERENCES contacts (business_id, id) ON DELETE SET NULL (contact_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS calls_external_uq ON calls (provider, external_id) WHERE external_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS calls_recent_idx ON calls (business_id, started_at DESC);

ALTER TABLE phone_numbers ENABLE ROW LEVEL SECURITY;
ALTER TABLE calls         ENABLE ROW LEVEL SECURITY;
