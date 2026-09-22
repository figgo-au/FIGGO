"""Agentic-1 (KAN-16) — tests for the vector store and embedder.

Two layers, mirroring how `test_agent.py` is structured:

- **Fake-embedder tests** (always run, fast) prove the store's mechanics: upsert, update,
  namespace isolation, tenant isolation, ranking, limits, thresholds.
- **Real-embedding tests** (marked `slow`) prove semantic search actually works on the real
  listing book — that "family home near the water" finds the waterfront property. They load
  a ~50MB local model on first run. Skip with `pytest -m "not slow"`.

The pgvector implementation is deliberately not tested here: it needs a live Postgres,
which is Backend-1 and isn't built yet. It shares the interface and semantics, so these
tests apply to it unchanged once a DATABASE_URL exists.
"""

from __future__ import annotations

import pytest

from crm import embeddings, vectors
from crm.vectors import NS_COMPANY, NS_LISTINGS, MemoryVectorStore

pytestmark = pytest.mark.gemini  # no provider pinning needed; keeps conftest out of the way


# --- Deterministic fake embedder ---------------------------------------------


@pytest.fixture
def fake_embed(monkeypatch):
    """Maps text to a vector by keyword, so similarity is predictable without a model."""
    axes = ["balmain", "waterfront", "rental", "commission"]

    def _embed(texts):
        out = []
        for t in texts:
            low = t.lower()
            v = [1.0 if word in low else 0.0 for word in axes]
            out.append(v if any(v) else [0.25, 0.25, 0.25, 0.25])
        return out

    monkeypatch.setattr(embeddings, "embed", _embed)
    monkeypatch.setattr(embeddings, "embed_one", lambda t: _embed([t])[0])


@pytest.fixture
def store(fake_embed):
    return MemoryVectorStore()


# --- Store mechanics ----------------------------------------------------------


def test_upsert_then_search_returns_the_document(store):
    store.upsert(NS_LISTINGS, "cameron-st", "Terrace in Balmain")
    hits = store.search(NS_LISTINGS, "balmain")
    assert [h.doc_id for h in hits] == ["cameron-st"]


def test_upsert_same_doc_id_updates_rather_than_duplicating(store):
    store.upsert(NS_LISTINGS, "cameron-st", "Terrace in Balmain")
    store.upsert(NS_LISTINGS, "cameron-st", "Renovated terrace in Balmain")
    assert store.count(NS_LISTINGS) == 1
    assert "Renovated" in store.search(NS_LISTINGS, "balmain")[0].content


def test_namespaces_are_isolated(store):
    """A question about fees must never return a property."""
    store.upsert(NS_LISTINGS, "cameron-st", "Terrace in Balmain")
    store.upsert(NS_COMPANY, "fees", "Our commission is 2%")

    assert [h.doc_id for h in store.search(NS_LISTINGS, "commission")] == ["cameron-st"]
    assert [h.doc_id for h in store.search(NS_COMPANY, "balmain")] == ["fees"]


def test_agency_scoping_isolates_tenants(store):
    """Backend-12: one agency must never see another's documents."""
    store.upsert(NS_LISTINGS, "a1", "Terrace in Balmain", agency_id="agency-a")
    store.upsert(NS_LISTINGS, "b1", "Terrace in Balmain", agency_id="agency-b")

    hits = store.search(NS_LISTINGS, "balmain", agency_id="agency-a")
    assert [h.doc_id for h in hits] == ["a1"]


def test_search_without_agency_id_sees_everything(store):
    store.upsert(NS_LISTINGS, "a1", "Terrace in Balmain", agency_id="agency-a")
    store.upsert(NS_LISTINGS, "b1", "Terrace in Balmain", agency_id="agency-b")
    assert len(store.search(NS_LISTINGS, "balmain")) == 2


def test_results_are_ranked_by_similarity(store):
    store.upsert(NS_LISTINGS, "match", "Waterfront home")
    store.upsert(NS_LISTINGS, "other", "Rental apartment")
    hits = store.search(NS_LISTINGS, "waterfront")
    assert hits[0].doc_id == "match"
    assert hits[0].score > hits[-1].score


def test_limit_caps_results(store):
    for i in range(6):
        store.upsert(NS_LISTINGS, f"doc{i}", "Terrace in Balmain")
    assert len(store.search(NS_LISTINGS, "balmain", limit=3)) == 3


def test_min_score_filters_weak_matches(store):
    store.upsert(NS_LISTINGS, "strong", "Waterfront home")
    store.upsert(NS_LISTINGS, "weak", "Rental apartment")
    hits = store.search(NS_LISTINGS, "waterfront", min_score=0.9)
    assert [h.doc_id for h in hits] == ["strong"]


def test_metadata_round_trips(store):
    store.upsert(NS_LISTINGS, "cameron-st", "Terrace in Balmain",
                 metadata={"beds": 3, "type": "for_sale"})
    assert store.search(NS_LISTINGS, "balmain")[0].metadata["beds"] == 3


def test_delete_removes_only_the_named_document(store):
    store.upsert(NS_LISTINGS, "a", "Terrace in Balmain")
    store.upsert(NS_LISTINGS, "b", "Waterfront home")
    store.delete(NS_LISTINGS, "a")
    assert store.count(NS_LISTINGS) == 1


def test_clear_namespace_leaves_other_namespaces_intact(store):
    store.upsert(NS_LISTINGS, "a", "Terrace in Balmain")
    store.upsert(NS_COMPANY, "fees", "Our commission is 2%")
    store.clear(NS_LISTINGS)
    assert store.count(NS_LISTINGS) == 0
    assert store.count(NS_COMPANY) == 1


def test_upsert_many_batches(store):
    n = store.upsert_many(NS_LISTINGS, [
        {"doc_id": "a", "content": "Terrace in Balmain"},
        {"doc_id": "b", "content": "Waterfront home"},
    ])
    assert n == 2 and store.count(NS_LISTINGS) == 2


def test_empty_batch_is_a_noop(store):
    assert store.upsert_many(NS_LISTINGS, []) == 0


def test_search_on_empty_store_returns_nothing(store):
    assert store.search(NS_LISTINGS, "anything") == []


# --- Factory ------------------------------------------------------------------


def test_factory_uses_memory_store_without_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    vectors.reset_store()
    assert isinstance(vectors.get_store(), MemoryVectorStore)
    vectors.reset_store()


# --- Embedder config -----------------------------------------------------------


def test_default_embedder_is_local(monkeypatch):
    monkeypatch.delenv("CARETIDE_EMBEDDER", raising=False)
    assert embeddings.backend() == "local"


def test_dimensions_match_the_migration_column_width(monkeypatch):
    """The SQL declares vector(384); drift here means silent insert failures."""
    monkeypatch.delenv("CARETIDE_EMBEDDER", raising=False)
    monkeypatch.delenv("CARETIDE_LOCAL_EMBED_MODEL", raising=False)
    assert embeddings.dimensions() == 384


def test_unknown_model_raises_rather_than_guessing(monkeypatch):
    monkeypatch.setenv("CARETIDE_LOCAL_EMBED_MODEL", "not-a-real-model")
    with pytest.raises(embeddings.EmbeddingError):
        embeddings.dimensions()


# --- Real embeddings over the real listing book --------------------------------


@pytest.mark.slow
def test_real_semantic_search_finds_the_waterfront_home():
    """The point of the whole task: meaning-based search, not keyword matching.

    "family home near the water" shares no significant words with the Birchgrove
    listing, so a keyword search would miss it entirely.
    """
    from crm import listings

    store = MemoryVectorStore()
    store.upsert_many(NS_LISTINGS, [
        {"doc_id": l["id"], "content": listings.embedding_text(l),
         "metadata": {"type": l["type"]}}
        for l in listings.all_listings()
    ])

    # Indexed via `embedding_text`, exactly as production does. An earlier version of this
    # test indexed a thinner "address. summary" string and ranked a lesser water-view
    # property first -- direct evidence for mitigation 1 of the KAN-16 finding: richer
    # document text is what buys the separation.
    assert store.search(NS_LISTINGS, "family home near the water")[0].doc_id == "wharf-rd"


@pytest.mark.slow
def test_real_semantic_search_matches_topic_not_keywords():
    """Topical questions resolve to the right document with a clear margin."""
    store = MemoryVectorStore()
    store.upsert_many(NS_COMPANY, [
        {"doc_id": "fees", "content": "We charge 2% commission on the sale price."},
        {"doc_id": "parking", "content": "Metered parking is available on Darling Street."},
        {"doc_id": "team", "content": "Sophie Wren is our principal and selling agent."},
    ])

    for query, expected in [
        ("what is your commission rate", "fees"),
        ("where do I park", "parking"),
        ("who runs the agency", "team"),
    ]:
        hits = store.search(NS_COMPANY, query, limit=2)
        assert hits[0].doc_id == expected, f"{query!r} -> {hits[0].doc_id}"


@pytest.mark.slow
def test_indirect_phrasing_separates_weakly_on_short_documents():
    """Documents a real limitation, so it is visible rather than discovered in a demo.

    The small local model ranks confidently on topical queries (~0.25 margin) but barely
    separates indirect, idiomatic ones over one-line documents. "can I speak to the person
    in charge" lands on the commission doc, ahead of the doc naming the principal, by
    under 0.01 -- noise, not signal.

    Mitigations when this bites in Agentic-2/3, cheapest first:
      1. Index richer text per document -- one-liners carry very little signal.
      2. Add keyword/BM25 scoring alongside vectors (hybrid search).
      3. Move to a larger embedding model (bge-base, or hosted Voyage).
    """
    store = MemoryVectorStore()
    store.upsert_many(NS_COMPANY, [
        {"doc_id": "fees", "content": "We charge 2% commission on the sale price."},
        {"doc_id": "team", "content": "Sophie Wren is our principal and selling agent."},
    ])

    hits = store.search(NS_COMPANY, "can I speak to the person in charge", limit=2)
    margin = hits[0].score - hits[1].score
    assert margin < 0.05, (
        f"separation improved to {margin:.3f} -- if this is a real fix, update this test "
        "and the retrieval-quality note in docs/CURRENT_TASKS.md"
    )
