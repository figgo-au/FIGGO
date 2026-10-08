-- 010_bookings.sql -- the one booking system every layer uses: staff in the app, the AI in a
-- chat or DM, the AI on a phone call. Times are UTC; the business's timezone turns them into
-- local hours for display and for working out free slots (crm/scheduling.py).
--
-- Overlaps are prevented in code, under a per-business advisory lock (check, then insert, in
-- one transaction), not by an exclusion constraint: whether two bookings clash depends on the
-- buffer the business has set, which a constraint can't read.

CREATE TABLE IF NOT EXISTS bookings (
    id               text        PRIMARY KEY,
    business_id      text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    contact_id       text        NOT NULL,
    member_id        text,
    listing_id       text,
    kind             text        NOT NULL,           -- inspection|appraisal|appointment|callback|...
    title            text,
    starts_at        timestamptz NOT NULL,
    ends_at          timestamptz NOT NULL,
    status           text        NOT NULL DEFAULT 'confirmed',  -- confirmed|cancelled|completed|no_show
    location         text,
    notes            text,
    created_via      text        NOT NULL DEFAULT 'staff',      -- staff|ai_chat|ai_voice|customer
    conversation_id  text,
    call_id          text,
    reminder_sent_at timestamptz,
    is_sample        boolean     NOT NULL DEFAULT false,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    FOREIGN KEY (business_id, contact_id) REFERENCES contacts (business_id, id) ON DELETE CASCADE,
    FOREIGN KEY (business_id, member_id) REFERENCES team_members (business_id, id)
        ON DELETE SET NULL (member_id)
);
CREATE INDEX IF NOT EXISTS bookings_time_idx ON bookings (business_id, starts_at);
CREATE INDEX IF NOT EXISTS bookings_member_idx ON bookings (business_id, member_id, starts_at);
CREATE INDEX IF NOT EXISTS bookings_contact_idx ON bookings (business_id, contact_id, starts_at);

ALTER TABLE bookings ENABLE ROW LEVEL SECURITY;
