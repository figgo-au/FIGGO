-- 010_listing_requests.sql: what the owner asks FIGGO to make for a product, chosen on the
-- Add product steps (pages/products/NewListingPage.tsx): pictures for the product's
-- profile, Instagram and Facebook, and a product reel (2 Dec 2026).
--
-- Additive only: one new table. Code already deployed never reads it.
--
-- Nothing makes the pictures yet. A request is saved as 'waiting'; Pai, the AI agent that
-- will make them (docs/PAI_AGENT.md on the pai-agent-design branch), starts a run from each
-- waiting request. A product has at most one waiting request: choosing again replaces it,
-- so an owner who changes their mind never queues the same work twice.
--
-- choices holds the owner's choices as JSON, checked by the server first (app.py,
-- ListingRequestIn):
--   {"pictures": [{"platform": "instagram", "templates": ["hero_poster"], "note": "...",
--                  "logo": true, "same_as_instagram": false}, ...],
--    "offer": {"text": "20% off until Sunday", "confirmed": true} or null,
--    "reel": {"templates": ["slow_push_in"], "note": "", "logo": false} or null}
-- JSON rather than columns because the places and the templates will grow, and only Pai
-- reads them.

CREATE TABLE figgo.listing_requests (
    id            uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id   uuid        NOT NULL REFERENCES figgo.businesses (id) ON DELETE CASCADE,
    product_id    uuid        NOT NULL,
    choices       jsonb       NOT NULL CHECK (jsonb_typeof(choices) = 'object'),
    -- 'waiting' for now; Pai adds its own (listing_requests.py). No CHECK on the values,
    -- as for posts.status, so a new status never needs a destructive migration.
    status        text        NOT NULL DEFAULT 'waiting',
    requested_by  uuid        NOT NULL,             -- the person who made the choices
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    -- The product must be the same business's (the key 009_posts added to products).
    FOREIGN KEY (business_id, product_id) REFERENCES figgo.products (business_id, id)
        ON DELETE CASCADE
);

-- One waiting request per product: saving again replaces it (listing_requests.save).
CREATE UNIQUE INDEX listing_requests_one_waiting_idx
    ON figgo.listing_requests (business_id, product_id) WHERE status = 'waiting';

-- A product's requests, newest first.
CREATE INDEX listing_requests_product_idx
    ON figgo.listing_requests (business_id, product_id, created_at DESC);

-- Row-level security on, with no policies: only our server can read or write it.
ALTER TABLE figgo.listing_requests ENABLE ROW LEVEL SECURITY;
