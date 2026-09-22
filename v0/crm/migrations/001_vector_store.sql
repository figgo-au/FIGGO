-- 001_vector_store.sql — pgvector setup for semantic search.
-- Task: Agentic-1 (KAN-16). Applies on top of Backend-1's Postgres.
--
-- Run once against the project database:
--     psql "$DATABASE_URL" -f crm/migrations/001_vector_store.sql
--
-- Supabase and Neon both ship the `vector` extension; it just needs enabling.
--
-- ⚠ DIMENSION IS TIED TO THE EMBEDDING MODEL.
--   384 matches the default local model (BAAI/bge-small-en-v1.5), set in
--   `crm/embeddings.py`. Switching to Voyage (1024) or OpenAI (1536) means altering
--   this column and re-embedding every row — `embeddings.dimensions()` is the
--   authority on the correct width.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS embeddings (
    id          BIGSERIAL PRIMARY KEY,

    -- Which corpus this belongs to: 'listings' or 'company_knowledge'.
    -- Keeps unrelated documents from surfacing in each other's searches.
    namespace   TEXT NOT NULL,

    -- Caller's own id for the document, e.g. a listing id like 'cameron-st'.
    -- Unique per namespace per agency, so re-indexing updates instead of duplicating.
    doc_id      TEXT NOT NULL,

    -- Multi-tenancy (Backend-12). NULL means shared/not-yet-scoped.
    agency_id   TEXT,

    content     TEXT NOT NULL,
    metadata    JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding   vector(384) NOT NULL,

    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Backs the ON CONFLICT in upsert_many(). NULLS NOT DISTINCT so rows with a NULL
-- agency_id still collide on re-index rather than duplicating — without it, Postgres
-- treats every NULL as unique and re-indexing would grow the table forever.
CREATE UNIQUE INDEX IF NOT EXISTS embeddings_identity_idx
    ON embeddings (namespace, doc_id, agency_id) NULLS NOT DISTINCT;

-- Approximate-nearest-neighbour index for the `<=>` cosine operator.
-- HNSW is slower to build than IVFFlat but needs no training step and stays accurate
-- as rows are added, which suits a listing book that changes constantly.
CREATE INDEX IF NOT EXISTS embeddings_vector_idx
    ON embeddings USING hnsw (embedding vector_cosine_ops);

-- Every search filters on namespace, and on agency_id once multi-tenancy lands.
CREATE INDEX IF NOT EXISTS embeddings_scope_idx
    ON embeddings (namespace, agency_id);
