"""Text -> vector, behind one swappable interface.

Which model runs is an env var, not a code change:

    CARETIDE_EMBEDDER=local     (default) runs on this machine, no API key
    CARETIDE_EMBEDDER=voyage    Voyage AI  (Anthropic's recommended embedding partner)
    CARETIDE_EMBEDDER=openai    OpenAI embeddings

`local` is the default deliberately. Anthropic does not sell an embeddings API, so using
Claude for chat does not give us embeddings for free -- they are a separate purchase. A
local model means retrieval work is not blocked on procurement, and the hosted options are
a one-line switch once keys exist.

IMPORTANT: the vector column in Postgres is a fixed width, so changing embedder changes
`dimensions()` and requires a migration. See `crm/migrations/001_vector_store.sql`.
"""

from __future__ import annotations

import functools
import logging
import os

log = logging.getLogger(__name__)


class EmbeddingError(Exception):
    """Any failure producing vectors: missing model, missing key, provider down."""


# model name -> vector width. The store's column width must match whichever is active.
_DIMENSIONS = {
    "BAAI/bge-small-en-v1.5": 384,
    "voyage-3": 1024,
    "text-embedding-3-small": 1536,
}


def backend() -> str:
    return os.getenv("CARETIDE_EMBEDDER", "local").strip().lower()


def model_name() -> str:
    if backend() == "voyage":
        return os.getenv("CARETIDE_VOYAGE_MODEL", "voyage-3")
    if backend() == "openai":
        return os.getenv("CARETIDE_OPENAI_EMBED_MODEL", "text-embedding-3-small")
    return os.getenv("CARETIDE_LOCAL_EMBED_MODEL", "BAAI/bge-small-en-v1.5")


def dimensions() -> int:
    """Vector width of the active model. The DB column must be declared to match."""
    name = model_name()
    if name not in _DIMENSIONS:
        raise EmbeddingError(
            f"unknown embedding model {name!r} -- add its width to _DIMENSIONS "
            "and migrate the vector column to match"
        )
    return _DIMENSIONS[name]


# --- Local (fastembed / ONNX) -------------------------------------------------


@functools.lru_cache(maxsize=1)
def _local_model():
    """Loaded once and cached. First call downloads ~50MB, afterwards it's local."""
    try:
        from fastembed import TextEmbedding
    except ImportError as exc:  # pragma: no cover - dependency is in requirements
        raise EmbeddingError("fastembed is not installed") from exc
    return TextEmbedding(model_name())


def _embed_local(texts: list[str]) -> list[list[float]]:
    return [list(map(float, v)) for v in _local_model().embed(texts)]


# --- Voyage -------------------------------------------------------------------


def _embed_voyage(texts: list[str]) -> list[list[float]]:
    try:
        import voyageai
    except ImportError as exc:
        raise EmbeddingError("voyageai is not installed") from exc

    key = os.getenv("VOYAGE_API_KEY")
    if not key:
        raise EmbeddingError("VOYAGE_API_KEY is not set")
    result = voyageai.Client(api_key=key).embed(texts, model=model_name())
    return [list(map(float, v)) for v in result.embeddings]


# --- OpenAI -------------------------------------------------------------------


def _embed_openai(texts: list[str]) -> list[list[float]]:
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise EmbeddingError("openai is not installed") from exc

    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise EmbeddingError("OPENAI_API_KEY is not set")
    resp = OpenAI(api_key=key).embeddings.create(model=model_name(), input=texts)
    return [list(map(float, d.embedding)) for d in resp.data]


# --- Public API ---------------------------------------------------------------

_BACKENDS = {"local": _embed_local, "voyage": _embed_voyage, "openai": _embed_openai}


def embed(texts: list[str]) -> list[list[float]]:
    """Embed a batch. Batching matters -- hosted providers charge and rate-limit per call."""
    if not texts:
        return []

    fn = _BACKENDS.get(backend())
    if fn is None:
        raise EmbeddingError(f"unknown CARETIDE_EMBEDDER {backend()!r}")

    try:
        vectors = fn(texts)
    except EmbeddingError:
        raise
    except Exception as exc:
        log.warning("embedding failed (%s): %s", type(exc).__name__, exc)
        raise EmbeddingError(str(exc)) from exc

    if len(vectors) != len(texts):
        raise EmbeddingError(f"expected {len(texts)} vectors, got {len(vectors)}")
    return vectors


def embed_one(text: str) -> list[float]:
    return embed([text])[0]
