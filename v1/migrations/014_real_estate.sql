-- 014_real_estate.sql -- the agency's listing book, rental-to-sales referrals (and the commission
-- share they earn), and alerts to people who asked to hear about places like a new listing.
-- Same conventions as 009: tenant column, composite keys, RLS on, additive only.
--
-- Prices: price_text is exactly what the agency published ("$2.1m - $2.3m", "Auction",
-- "$780 per week") and the only price the AI ever says. price_min/price_max/rent_pw are
-- numbers for filtering a search and never read aloud (underquoting rules, NSW and Victoria).

CREATE TABLE IF NOT EXISTS listings (
    id                 text        PRIMARY KEY,
    business_id        text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    ref                text,                            -- the agency's own reference, optional
    type               text        NOT NULL,            -- for_sale | for_rent
    status             text        NOT NULL DEFAULT 'available',  -- draft|available|under_offer|sold|leased|withdrawn
    address            text        NOT NULL,
    suburb             text        NOT NULL,
    postcode           text,
    property_kind      text,                            -- house|apartment|townhouse|terrace|land|other
    beds               integer     NOT NULL DEFAULT 0,
    baths              integer     NOT NULL DEFAULT 0,
    parking            integer     NOT NULL DEFAULT 0,
    headline           text,
    description        text,
    features           text[]      NOT NULL DEFAULT '{}',
    price_text         text,
    price_min          bigint,
    price_max          bigint,
    rent_pw            integer,
    available_from     text,
    open_home          text,
    agent_member_id    text,
    photos             jsonb       NOT NULL DEFAULT '[]'::jsonb,
    listed_at          timestamptz,
    status_changed_at  timestamptz,
    is_sample          boolean     NOT NULL DEFAULT false,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    FOREIGN KEY (business_id, agent_member_id) REFERENCES team_members (business_id, id)
        ON DELETE SET NULL (agent_member_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS listings_ref_uq ON listings (business_id, lower(ref)) WHERE ref IS NOT NULL;
CREATE INDEX IF NOT EXISTS listings_search_idx ON listings (business_id, type, status, suburb);

-- A rental client (tenant or landlord) who mentions selling, passed from the property
-- manager to a sales agent. The share is what the referrer earns of the sale commission.
CREATE TABLE IF NOT EXISTS referrals (
    id                   text        PRIMARY KEY,
    business_id          text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    contact_id           text        NOT NULL,
    kind                 text        NOT NULL DEFAULT 'rental_to_sales',
    status               text        NOT NULL DEFAULT 'new',     -- new|contacted|appraisal|listed|won|lost
    from_member_id       text,
    to_member_id         text,
    listing_id           text,
    property_address     text,
    notes                text,
    share_pct            numeric(5,2),
    sale_price           numeric(14,2),
    commission_rate_pct  numeric(5,3),
    commission_amount    numeric(12,2),
    closed_at            timestamptz,
    is_sample            boolean     NOT NULL DEFAULT false,
    created_at           timestamptz NOT NULL DEFAULT now(),
    updated_at           timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    FOREIGN KEY (business_id, contact_id) REFERENCES contacts (business_id, id) ON DELETE CASCADE,
    FOREIGN KEY (business_id, from_member_id) REFERENCES team_members (business_id, id)
        ON DELETE SET NULL (from_member_id),
    FOREIGN KEY (business_id, to_member_id) REFERENCES team_members (business_id, id)
        ON DELETE SET NULL (to_member_id),
    FOREIGN KEY (business_id, listing_id) REFERENCES listings (business_id, id)
        ON DELETE SET NULL (listing_id)
);
CREATE INDEX IF NOT EXISTS referrals_recent_idx ON referrals (business_id, created_at DESC);

-- One alert per listing per person, ever: the unique key is what makes re-running the
-- matcher (a listing edited, the button pressed twice) send nothing twice.
CREATE TABLE IF NOT EXISTS listing_alerts (
    id               text        PRIMARY KEY,
    business_id      text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    listing_id       text        NOT NULL,
    contact_id       text        NOT NULL,
    trigger          text        NOT NULL,              -- new_listing | back_on_market | manual
    status           text        NOT NULL DEFAULT 'task',  -- sent|task|done|skipped|failed
    channel          text,
    conversation_id  text,
    reason           text,
    message          text,
    sent_at          timestamptz,
    is_sample        boolean     NOT NULL DEFAULT false,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    UNIQUE (business_id, listing_id, contact_id),
    FOREIGN KEY (business_id, listing_id) REFERENCES listings (business_id, id) ON DELETE CASCADE,
    FOREIGN KEY (business_id, contact_id) REFERENCES contacts (business_id, id) ON DELETE CASCADE
);

-- Bookings already carry a listing_id (010); now that listings exist, tie it to one. NOT VALID
-- skips checking old rows, so this can't fail on data written before the table existed.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'bookings_listing_fk') THEN
        ALTER TABLE bookings ADD CONSTRAINT bookings_listing_fk
            FOREIGN KEY (business_id, listing_id) REFERENCES listings (business_id, id)
            ON DELETE SET NULL (listing_id) NOT VALID;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS bookings_listing_idx ON bookings (business_id, listing_id) WHERE listing_id IS NOT NULL;

ALTER TABLE listings       ENABLE ROW LEVEL SECURITY;
ALTER TABLE referrals      ENABLE ROW LEVEL SECURITY;
ALTER TABLE listing_alerts ENABLE ROW LEVEL SECURITY;
