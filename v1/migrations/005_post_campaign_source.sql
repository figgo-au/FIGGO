-- 005_post_campaign_source.sql -- was this campaign written from a real conversation, or
-- auto-generated at signup ("baseline")? Nikhil's proposal, 2026-09-29.
--
-- Unlike expired/approved_at, this backfills safely: the baseline auto-generator doesn't
-- exist yet, so every campaign that exists today genuinely was customer-initiated. Default
-- 'customer', not null.

ALTER TABLE campaigns ADD COLUMN IF NOT EXISTS source text NOT NULL DEFAULT 'customer';
ALTER TABLE posts ADD COLUMN IF NOT EXISTS source text NOT NULL DEFAULT 'customer';
