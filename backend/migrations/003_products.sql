-- 003_products.sql: the Products tab's catalogue (FIGG-11). One row per product a business
-- sells. A product is created here first; later it is enhanced by AI, given a design, and
-- posted (FIGG-12, FIGG-13).
--
-- The same columns suit every kind of business. What differs by kind (a café's
-- ingredients, a home store's dimensions, a property's bedrooms) goes in custom_fields:
-- the form suggests the usual ones for the business's kind (frontend/src/lib/products.ts),
-- and the owner can add their own.
--
-- In the figgo schema, like every FIGGO table (see db.py). No IF NOT EXISTS, on purpose.

CREATE TABLE figgo.products (
    id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id      uuid        NOT NULL REFERENCES figgo.businesses (id) ON DELETE CASCADE,
    name             text        NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 200),
    -- The kind of product within the business ("Coffee beans", "Candles", "House").
    category         text        NOT NULL CHECK (length(btrim(category)) BETWEEN 1 AND 100),
    description      text,                          -- in the owner's own words
    -- Exactly as the owner typed it ("$12", "From $45", "Auction"). Shown as it is; the AI
    -- never changes it, and never states a price that isn't here (and, for real estate,
    -- never anything but the price the agency published: underquoting rules).
    price_text       text,
    target_audience  text,                          -- who it's for
    -- Facts about the product, one per item: the only facts the AI may use.
    features         jsonb       NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(features) = 'array'),
    availability     text
        CHECK (availability IN ('in_stock', 'out_of_stock', 'made_to_order', 'seasonal')),
    -- The owner's own details, as [{"label": "Size", "value": "250 ml"}, ...].
    custom_fields    jsonb       NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(custom_fields) = 'array'),
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now()
);

-- The Products tab lists a business's products, newest first.
CREATE INDEX products_business_recent_idx ON figgo.products (business_id, created_at DESC);

-- Row-level security on, with no policies: Supabase's public API can neither read nor
-- write this table. Only our server can, through DATABASE_URL.
ALTER TABLE figgo.products ENABLE ROW LEVEL SECURITY;
