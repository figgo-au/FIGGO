"""Vector store — index text, search it by meaning.

The retrieval engine behind listings search (Agentic-2) and the company knowledge base
(Agentic-3). Two interchangeable implementations behind one interface:

    PgVectorStore     Postgres + pgvector. Production. Activates when DATABASE_URL is set.
    MemoryVectorStore Pure Python. Used when there is no DATABASE_URL.

Both implementations pass the same tests, so behaviour is identical either way and the
choice is one env var. The in-memory path is what keeps a fresh clone and the whole test
suite runnable with no database at all.

Postgres connections come from `crm.db` -- the same pool `crm/store.py` uses -- rather
than this module opening its own.

    DATABASE_URL=postgresql://user:pass@host/db     -> pgvector
    (unset)                                         -> in-memory

Namespaces keep unrelated corpora apart: "listings" and "company_knowledge" are searched
separately, so a question about commission never returns a terrace in Balmain.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Protocol

from . import db, embeddings

log = logging.getLogger(__name__)

# Corpus names. Add to this rather than passing loose strings around.
NS_LISTINGS = "listings"
NS_COMPANY = "company_knowledge"


@dataclass
class SearchResult:
    doc_id: str
    content: str
    score: float                      # cosine similarity, 1.0 = identical
    metadata: dict[str, Any] = field(default_factory=dict)


class VectorStore(Protocol):
    def upsert(self, namespace: str, doc_id: str, content: str,
               metadata: dict | None = None, agency_id: str | None = None) -> None: ...

    def upsert_many(self, namespace: str, docs: list[dict],
                    agency_id: str | None = None) -> int: ...

    def search(self, namespace: str, query: str, limit: int = 5,
               agency_id: str | None = None,
               min_score: float = 0.0) -> list[SearchResult]: ...

    def delete(self, namespace: str, doc_id: str, agency_id: str | None = None) -> None: ...

    def clear(self, namespace: str | None = None) -> None: ...

    def count(self, namespace: str | None = None) -> int: ...


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


# --- In-memory ----------------------------------------------------------------


class MemoryVectorStore:
    """Dict-backed store. Exact search, no index -- fine to a few thousand documents.

    Same semantics as the pgvector implementation so tests written against one hold for
    the other. Everything is lost on restart, which is acceptable because the corpora are
    rebuilt from the listings table and the knowledge base on startup.
    """

    def __init__(self) -> None:
        # (namespace, agency_id, doc_id) -> record
        self._docs: dict[tuple, dict] = {}

    def upsert(self, namespace, doc_id, content, metadata=None, agency_id=None):
        self.upsert_many(namespace, [{"doc_id": doc_id, "content": content,
                                      "metadata": metadata or {}}], agency_id)

    def upsert_many(self, namespace, docs, agency_id=None):
        if not docs:
            return 0
        vectors = embeddings.embed([d["content"] for d in docs])
        for doc, vector in zip(docs, vectors):
            self._docs[(namespace, agency_id, doc["doc_id"])] = {
                "doc_id": doc["doc_id"],
                "content": doc["content"],
                "metadata": doc.get("metadata") or {},
                "vector": vector,
            }
        return len(docs)

    def search(self, namespace, query, limit=5, agency_id=None, min_score=0.0):
        q = embeddings.embed_one(query)
        hits = [
            SearchResult(
                doc_id=rec["doc_id"],
                content=rec["content"],
                score=_cosine(q, rec["vector"]),
                metadata=rec["metadata"],
            )
            for (ns, aid, _), rec in self._docs.items()
            if ns == namespace and (agency_id is None or aid == agency_id)
        ]
        hits = [h for h in hits if h.score >= min_score]
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:limit]

    def delete(self, namespace, doc_id, agency_id=None):
        self._docs.pop((namespace, agency_id, doc_id), None)

    def clear(self, namespace=None):
        if namespace is None:
            self._docs.clear()
        else:
            for key in [k for k in self._docs if k[0] == namespace]:
                del self._docs[key]

    def count(self, namespace=None):
        if namespace is None:
            return len(self._docs)
        return sum(1 for k in self._docs if k[0] == namespace)


# --- Postgres + pgvector ------------------------------------------------------


class PgVectorStore:
    """Postgres-backed store. Requires the schema in `crm/migrations/001_vector_store.sql`.

    Vectors go over the wire as pgvector's literal text form -- '[0.1,0.2,...]' -- which
    avoids needing the pgvector Python bindings on top of psycopg.

    `<=>` is pgvector's cosine *distance* operator, so similarity is `1 - distance`. The
    HNSW index in the migration makes that operator fast; without the index this still
    works, just linearly.
    """

    def __init__(self, dsn: str | None = None) -> None:
        # `dsn` is kept only so an explicit connection string can still be passed in a
        # test. Normal use goes through `crm.db`, which owns the DATABASE_URL.
        self.dsn = dsn or db.dsn()

    def _connect(self):
        """Borrow a pooled, autocommit connection from `crm.db`.

        This used to open a fresh psycopg connection per operation, which costs roughly
        1.8 seconds against a hosted Postgres -- TLS handshake and auth, every single
        call -- and then paid a COMMIT round trip on every read because the connection
        was not in autocommit. Indexing 26 listings meant 26 of those. `crm.db` already
        solved both for the contacts and calls tables; this shares that pool rather than
        keeping a second, slower path to the same database.
        """
        return db.connect()

    @staticmethod
    def _literal(vector: list[float]) -> str:
        return "[" + ",".join(repr(float(x)) for x in vector) + "]"

    def upsert(self, namespace, doc_id, content, metadata=None, agency_id=None):
        self.upsert_many(namespace, [{"doc_id": doc_id, "content": content,
                                      "metadata": metadata or {}}], agency_id)

    def upsert_many(self, namespace, docs, agency_id=None):
        if not docs:
            return 0
        import json

        vectors = embeddings.embed([d["content"] for d in docs])
        rows = [
            (namespace, d["doc_id"], agency_id, d["content"],
             json.dumps(d.get("metadata") or {}), self._literal(v))
            for d, v in zip(docs, vectors)
        ]
        with self._connect() as conn, conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO embeddings
                    (namespace, doc_id, agency_id, content, metadata, embedding)
                VALUES (%s, %s, %s, %s, %s::jsonb, %s::vector)
                ON CONFLICT (namespace, doc_id, agency_id) DO UPDATE
                    SET content   = EXCLUDED.content,
                        metadata  = EXCLUDED.metadata,
                        embedding = EXCLUDED.embedding,
                        updated_at = now()
                """,
                rows,
            )
        return len(rows)

    def search(self, namespace, query, limit=5, agency_id=None, min_score=0.0):
        q = self._literal(embeddings.embed_one(query))
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT doc_id, content, metadata, 1 - (embedding <=> %s::vector) AS score
                FROM embeddings
                WHERE namespace = %s
                  AND (%s::text IS NULL OR agency_id = %s)
                  AND 1 - (embedding <=> %s::vector) >= %s
                ORDER BY embedding <=> %s::vector
                LIMIT %s
                """,
                (q, namespace, agency_id, agency_id, q, min_score, q, limit),
            )
            return [
                SearchResult(doc_id=r[0], content=r[1], metadata=r[2] or {}, score=float(r[3]))
                for r in cur.fetchall()
            ]

    def delete(self, namespace, doc_id, agency_id=None):
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "DELETE FROM embeddings WHERE namespace = %s AND doc_id = %s "
                "AND (%s::text IS NULL OR agency_id = %s)",
                (namespace, doc_id, agency_id, agency_id),
            )

    def clear(self, namespace=None):
        with self._connect() as conn, conn.cursor() as cur:
            if namespace is None:
                cur.execute("DELETE FROM embeddings")
            else:
                cur.execute("DELETE FROM embeddings WHERE namespace = %s", (namespace,))

    def count(self, namespace=None):
        with self._connect() as conn, conn.cursor() as cur:
            if namespace is None:
                cur.execute("SELECT count(*) FROM embeddings")
            else:
                cur.execute("SELECT count(*) FROM embeddings WHERE namespace = %s", (namespace,))
            return int(cur.fetchone()[0])


# --- Factory ------------------------------------------------------------------

_store: VectorStore | None = None


def get_store() -> VectorStore:
    """The active store. pgvector when DATABASE_URL is set, otherwise in-memory."""
    global _store
    if _store is None:
        if db.is_enabled():
            log.info("vector store: pgvector (pooled via crm.db)")
            _store = PgVectorStore()
        else:
            log.info("vector store: in-memory (no DATABASE_URL)")
            _store = MemoryVectorStore()
    return _store


def set_store(store: VectorStore) -> None:
    """Override the active store. Used by tests."""
    global _store
    _store = store


def reset_store() -> None:
    """Forget the cached store so the next call re-reads the environment."""
    global _store
    _store = None
