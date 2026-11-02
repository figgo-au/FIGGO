-- 005_product_listing_copy.sql: a product's listing copy (FIGG-11, scenarios 2 to 5). The
-- AI drafts it from the owner's own fields (enhance.py); the owner reviews and edits it;
-- what they save lands here. The owner's own fields in 003 are never overwritten.
--
-- In the figgo schema, like every FIGGO table (see db.py).

ALTER TABLE figgo.products
    ADD COLUMN ai_tagline      text,
    ADD COLUMN ai_description  text,
    ADD COLUMN ai_highlights   jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(ai_highlights) = 'array'),
    -- When the owner last saved the listing copy.
    ADD COLUMN ai_enhanced_at  timestamptz;
