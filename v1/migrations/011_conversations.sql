-- 011_conversations.sql -- the AI front desk: where messages come from (connections), the
-- threads (conversations) and their messages, what the AI is allowed to say about the
-- business (knowledge), and what it has spent today (assistant_usage).
-- Same conventions as 009: tenant column, composite foreign keys, RLS on, additive only.

-- A linked account: Instagram/Facebook/WhatsApp through Zernio, Google Ads, the web chat.
CREATE TABLE IF NOT EXISTS channel_connections (
    id                   text        PRIMARY KEY,
    business_id          text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    provider             text        NOT NULL,            -- zernio|google_ads|webchat|twilio
    platform             text        NOT NULL,            -- instagram|facebook|whatsapp|google_ads|web|phone
    status               text        NOT NULL DEFAULT 'pending',   -- pending|connected|error|disconnected
    mode                 text        NOT NULL DEFAULT 'test',      -- live|test
    external_profile_id  text,
    external_account_id  text,
    handle               text,
    inbox_enabled        boolean     NOT NULL DEFAULT false,
    auto_reply           boolean     NOT NULL DEFAULT false,
    sync_cursor          text,
    last_synced_at       timestamptz,
    last_error           text,
    meta                 jsonb       NOT NULL DEFAULT '{}'::jsonb,
    created_at           timestamptz NOT NULL DEFAULT now(),
    updated_at           timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    UNIQUE (business_id, provider, platform)
);
CREATE INDEX IF NOT EXISTS channel_connections_profile_idx ON channel_connections (provider, external_profile_id);

-- One thread with one person on one channel. ai_transcript is the model's own view of the
-- thread, kept append-only (thinking blocks included) and never rebuilt from messages.
CREATE TABLE IF NOT EXISTS conversations (
    id                 text        PRIMARY KEY,
    business_id        text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    contact_id         text        NOT NULL,
    channel            text        NOT NULL,      -- web_chat|instagram_dm|facebook_dm|whatsapp
    connection_id      text,
    external_id        text,                      -- the provider's conversation id
    status             text        NOT NULL DEFAULT 'ai_active',  -- ai_active|needs_human|human_active|closed
    ai_enabled         boolean     NOT NULL DEFAULT true,
    language           text,
    intent             text,
    classification     text,
    summary            text,
    report             jsonb,
    ai_transcript      jsonb       NOT NULL DEFAULT '[]'::jsonb,
    cost_usd           numeric(10,4) NOT NULL DEFAULT 0,
    last_inbound_at    timestamptz,
    last_outbound_at   timestamptz,
    window_expires_at  timestamptz,               -- Instagram/WhatsApp 24-hour reply window
    followups_sent     integer     NOT NULL DEFAULT 0,
    next_followup_at   timestamptz,
    escalated_at       timestamptz,
    escalation_reason  text,
    closed_at          timestamptz,
    public_token       text,                      -- the web chat visitor's key to this thread
    is_test            boolean     NOT NULL DEFAULT false,   -- "Test as a customer" threads
    is_sample          boolean     NOT NULL DEFAULT false,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    FOREIGN KEY (business_id, contact_id) REFERENCES contacts (business_id, id) ON DELETE CASCADE,
    FOREIGN KEY (business_id, connection_id) REFERENCES channel_connections (business_id, id)
        ON DELETE SET NULL (connection_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS conversations_external_uq ON conversations (business_id, channel, external_id)
    WHERE external_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS conversations_token_uq ON conversations (public_token)
    WHERE public_token IS NOT NULL;
CREATE INDEX IF NOT EXISTS conversations_followup_idx ON conversations (next_followup_at)
    WHERE next_followup_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS conversations_recent_idx ON conversations (business_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS messages (
    id               text        PRIMARY KEY,
    business_id      text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    conversation_id  text        NOT NULL,
    direction        text        NOT NULL,           -- in|out
    author           text        NOT NULL,           -- customer|ai|staff|system
    body             text        NOT NULL,
    external_id      text,
    delivery         text,                           -- sent|failed|dryrun|stored|not_permitted
    error            text,
    meta             jsonb       NOT NULL DEFAULT '{}'::jsonb,
    at               timestamptz NOT NULL DEFAULT now(),
    is_sample        boolean     NOT NULL DEFAULT false,
    created_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    FOREIGN KEY (business_id, conversation_id) REFERENCES conversations (business_id, id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX IF NOT EXISTS messages_external_uq ON messages (business_id, external_id)
    WHERE external_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS messages_thread_idx ON messages (business_id, conversation_id, at);

-- What the AI may say about the business: opening hours detail, prices policy, parking,
-- services, FAQs. Written by the owner; the AI answers from these and nothing else.
CREATE TABLE IF NOT EXISTS knowledge_items (
    id           text        PRIMARY KEY,
    business_id  text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    title        text        NOT NULL,
    body         text        NOT NULL,
    category     text,
    source       text        NOT NULL DEFAULT 'manual',
    active       boolean     NOT NULL DEFAULT true,
    is_sample    boolean     NOT NULL DEFAULT false,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id)
);

-- The front desk's own daily spend, separate from campaign writing (usage_ledger) so a
-- customer's DM is never blocked by the owner writing a campaign at the same moment.
-- id is "<business_id>:<YYYY-MM-DD>".
CREATE TABLE IF NOT EXISTS assistant_usage (
    id           text        PRIMARY KEY,
    business_id  text        NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    day          date        NOT NULL,
    cost_usd     numeric(10,4) NOT NULL DEFAULT 0,
    turns        integer     NOT NULL DEFAULT 0,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id)
);
CREATE INDEX IF NOT EXISTS assistant_usage_day_idx ON assistant_usage (day);

ALTER TABLE channel_connections ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations       ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages            ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_items     ENABLE ROW LEVEL SECURITY;
ALTER TABLE assistant_usage     ENABLE ROW LEVEL SECURITY;
