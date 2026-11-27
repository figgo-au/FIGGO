-- 009_posts.sql: posts and their publishing to Instagram and Facebook (prototype M6,
-- 25 Nov 2026).
--
-- Additive only: two new tables, and a unique key on products that every existing row
-- already satisfies (id alone is the primary key). Code already deployed never reads these.
--
-- posts: one per post. A post is made from one of the business's products: its caption
--   starts as the product's listing copy, and its media is a COPY of a product photo (later
--   an M5 generated picture or clip), kept at media_path in the private bucket. A copy, not
--   a link, so an approved or live post's media can never change: the owner deleting the
--   photo, or a new generation, leaves the post as it was approved. source_kind/source_id
--   only say where the copy came from.
-- post_publications: one per post and platform. Each platform is published as its own
--   Zernio post, with its own key, status and retry (old branch's publisher, live-tested
--   22 Sep 2026).
--
-- Separation between businesses is enforced by the database too: a post's product must
-- be the same business's ((business_id, product_id) -> products (business_id, id)), and a
-- publication belongs to its post's business. Status columns have no CHECK on their values
-- (as for the CRM tables): validation is in code, so a new status never needs a
-- destructive migration.

ALTER TABLE figgo.products ADD CONSTRAINT products_business_id_id_key UNIQUE (business_id, id);

CREATE TABLE figgo.posts (
    id            uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id   uuid        NOT NULL REFERENCES figgo.businesses (id) ON DELETE CASCADE,
    product_id    uuid        NOT NULL,
    -- What is posted with the media. Instagram's limit is 2,200 characters.
    caption       text        NOT NULL CHECK (length(btrim(caption)) BETWEEN 1 AND 2200),
    media_type    text        NOT NULL CHECK (media_type IN ('image', 'video')),
    media_path    text        NOT NULL UNIQUE,      -- <business>/posts/<post>.<ext>
    source_kind   text        NOT NULL,             -- 'photo' (later 'generation')
    source_id     uuid,                             -- the photo or output it was copied from
    -- draft, approved, publishing, published, partial, failed (posts.py)
    status        text        NOT NULL DEFAULT 'draft',
    approved_at   timestamptz,
    approved_by   uuid,                             -- the person who approved it
    attempts      integer     NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    FOREIGN KEY (business_id, product_id) REFERENCES figgo.products (business_id, id),
    CHECK ((approved_at IS NULL) = (approved_by IS NULL))
);

CREATE INDEX posts_business_recent_idx ON figgo.posts (business_id, created_at DESC);
CREATE INDEX posts_product_idx ON figgo.posts (business_id, product_id);

ALTER TABLE figgo.posts ENABLE ROW LEVEL SECURITY;

CREATE TABLE figgo.post_publications (
    business_id        uuid        NOT NULL,
    post_id            uuid        NOT NULL,
    platform           text        NOT NULL,     -- instagram, facebook
    zernio_account_id  text        NOT NULL,     -- the business's account, at publish time
    zernio_post_id     text,                     -- set once Zernio accepts it
    -- pending, processing, published, failed (posts.py)
    status             text        NOT NULL DEFAULT 'pending',
    platform_post_url  text,                     -- the live post, from Zernio
    media_url          text,                     -- Zernio's copy of the media (kept 7 days)
    media_uploaded_at  timestamptz,
    last_error         text,                     -- a sentence for the owner
    published_at       timestamptz,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (business_id, post_id, platform),
    FOREIGN KEY (business_id, post_id) REFERENCES figgo.posts (business_id, id) ON DELETE CASCADE
);

ALTER TABLE figgo.post_publications ENABLE ROW LEVEL SECURITY;
