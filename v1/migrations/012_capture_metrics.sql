-- 012_capture_metrics.sql -- lead capture pages (a reel's "Are you interested?" page and the
-- link-in-bio hub), what visitors did on them, and post performance read back from the
-- platforms (views, reach, clicks...) for the client dashboard.
-- Same conventions as 009: tenant column, composite keys where tenant rows reference tenant
-- rows, RLS on, additive only.

CREATE TABLE IF NOT EXISTS capture_pages (
    id           text        PRIMARY KEY,
    business_id  text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    slug         text        NOT NULL UNIQUE,          -- /r/<slug>, public
    kind         text        NOT NULL,                 -- reel | link_hub
    post_id      text        REFERENCES posts(id) ON DELETE SET NULL,
    title        text,
    question     text,
    settings     jsonb       NOT NULL DEFAULT '{}'::jsonb,
    active       boolean     NOT NULL DEFAULT true,
    is_sample    boolean     NOT NULL DEFAULT false,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id)
);
CREATE INDEX IF NOT EXISTS capture_pages_post_idx ON capture_pages (business_id, post_id);

CREATE TABLE IF NOT EXISTS capture_events (
    id           text        PRIMARY KEY,
    business_id  text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    page_id      text        NOT NULL,
    kind         text        NOT NULL,                 -- view | popup | submit | chat_click | call_click
    visitor_key  text,
    contact_id   text,
    attribution  jsonb       NOT NULL DEFAULT '{}'::jsonb,
    at           timestamptz NOT NULL DEFAULT now(),
    is_sample    boolean     NOT NULL DEFAULT false,
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    FOREIGN KEY (business_id, page_id) REFERENCES capture_pages (business_id, id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS capture_events_page_idx ON capture_events (business_id, page_id, kind, at);

-- One row per post and platform, refreshed from the platform (through Zernio). Numbers the
-- platform didn't give stay NULL, never 0.
CREATE TABLE IF NOT EXISTS post_metrics (
    id               text        PRIMARY KEY,
    business_id      text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    post_id          text        NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    platform         text        NOT NULL,
    external_id      text,
    impressions      integer,
    reach            integer,
    views            integer,
    likes            integer,
    comments         integer,
    shares           integer,
    saves            integer,
    clicks           integer,
    engagement_rate  numeric(8,4),
    raw              jsonb,
    fetched_at       timestamptz NOT NULL DEFAULT now(),
    is_sample        boolean     NOT NULL DEFAULT false,
    created_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    UNIQUE (post_id, platform)
);
CREATE INDEX IF NOT EXISTS post_metrics_business_idx ON post_metrics (business_id, fetched_at DESC);

ALTER TABLE capture_pages  ENABLE ROW LEVEL SECURITY;
ALTER TABLE capture_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE post_metrics   ENABLE ROW LEVEL SECURITY;
