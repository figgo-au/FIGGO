-- 004_product_photos.sql: a product's photos (FIGG-11). The files themselves are in FIGGO's
-- private Storage bucket (storage.py); this records which belong to which product.
-- A photo is the owner's real picture of the product: shown as it is, never redrawn by an
-- AI model. Later (FIGG-12) it becomes the listing image.
--
-- In the figgo schema, like every FIGGO table (see db.py). No IF NOT EXISTS, on purpose.

CREATE TABLE figgo.product_photos (
    id            uuid        PRIMARY KEY,                 -- also the file's name in storage
    business_id   uuid        NOT NULL REFERENCES figgo.businesses (id) ON DELETE CASCADE,
    product_id    uuid        NOT NULL REFERENCES figgo.products (id) ON DELETE CASCADE,
    storage_path  text        NOT NULL UNIQUE,             -- <business>/<product>/<id>.jpg
    width         integer     NOT NULL CHECK (width > 0),
    height        integer     NOT NULL CHECK (height > 0),
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- A product's photos, in the order they were added (the first is the cover).
CREATE INDEX product_photos_product_idx ON figgo.product_photos (product_id, created_at);

-- Row-level security on, with no policies: Supabase's public API can neither read nor
-- write this table. Only our server can, through DATABASE_URL.
ALTER TABLE figgo.product_photos ENABLE ROW LEVEL SECURITY;
