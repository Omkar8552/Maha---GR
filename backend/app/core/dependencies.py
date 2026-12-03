"""
GR Sarthi – FastAPI dependency injection for singleton services.

Provides embedding model, FAISS index, BM25 index, and Gemini client as reusable
singletons loaded once at application startup, plus automatic FAISS <-> SQLite sync.
"""

from __future__ import annotations

import logging
from typing import Optional

import google.generativeai as genai

from app.core.config import settings
from app.core.text_utils import indic_tokenize

logger = logging.getLogger("gr_sarthi")

# ── Singleton holders ────────────────────────────────────────────────

_embedding_model = None
_faiss_index = None
_gemini_model = None
_bm25_index = None
_bm25_corpus_ids: list[str] = []


# ── Embedding Model ──────────────────────────────────────────────────

def get_embedding_model():
    """Return the singleton SentenceTransformer embedding model (offline-resilient)."""
    global _embedding_model
    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer
        logger.info(f"Loading embedding model: {settings.embedding_model}")
        try:
            _embedding_model = SentenceTransformer(settings.embedding_model, local_files_only=True)
        except Exception:
            _embedding_model = SentenceTransformer(settings.embedding_model)
        # Keep embedding_dimension aligned with the active model
        try:
            dim = _embedding_model.get_sentence_embedding_dimension()
            if dim and dim != settings.embedding_dimension:
                logger.info(
                    f"Updating active embedding_dimension from {settings.embedding_dimension} to {dim} for {settings.embedding_model}"
                )
                settings.embedding_dimension = dim
        except Exception:
            pass
        logger.info("Embedding model loaded successfully")
    return _embedding_model


# ── FAISS Index ──────────────────────────────────────────────────────

def get_faiss_index():
    """Return the singleton FAISS index wrapper."""
    global _faiss_index
    if _faiss_index is None:
        from app.ingestion.indexer import FAISSIndexer
        _faiss_index = FAISSIndexer()
        _faiss_index.load_or_create()
        logger.info(f"FAISS index ready with {_faiss_index.total_vectors} vectors")
    return _faiss_index


# ── Gemini Client ────────────────────────────────────────────────────

def get_gemini_model():
    """Return the singleton Gemini generative model."""
    global _gemini_model
    if _gemini_model is None:
        if not settings.gemini_api_key:
            logger.warning("GEMINI_API_KEY not set – using local extractive & semantic engine")
            return None
        genai.configure(api_key=settings.gemini_api_key)
        _gemini_model = genai.GenerativeModel(settings.gemini_model)
        logger.info(f"Gemini model initialized: {settings.gemini_model}")
    return _gemini_model


# ── BM25 Index ───────────────────────────────────────────────────────

def get_bm25_index():
    """Return the BM25 index (rebuilt when documents change)."""
    global _bm25_index
    return _bm25_index


def set_bm25_index(index, corpus_ids: list[str]):
    """Update the BM25 index after ingestion."""
    global _bm25_index, _bm25_corpus_ids
    _bm25_index = index
    _bm25_corpus_ids = corpus_ids


def get_bm25_corpus_ids() -> list[str]:
    return _bm25_corpus_ids


# ── Startup / Sync / Shutdown ────────────────────────────────────────

async def initialize_services():
    """Called during FastAPI lifespan startup to warm up models and verify persistence."""
    settings.ensure_directories()
    get_embedding_model()
    get_faiss_index()
    get_gemini_model()

    # Ensure FAISS index matches all indexed chunks in SQLite (fixes split-path / restart drift)
    await sync_faiss_with_db()

    # Build BM25 index from active indexed chunks
    await rebuild_bm25_index()
    logger.info("All services initialized")


async def sync_faiss_with_db():
    """
    Reconcile persistent FAISS index with SQLite DocumentChunks of indexed documents:
    - Embeds and adds any DB chunks missing from FAISS.
    - Removes any orphaned FAISS vectors whose DB chunk/document no longer exists.
    """
    from sqlalchemy import select
    from app.database.engine import async_session_factory
    from app.database.models import Document, DocumentChunk
    from app.ingestion.embedder import MultilingualEmbedder

    faiss_idx = get_faiss_index()
    if not faiss_idx:
        return

    # Ensure embedding model is loaded so settings.embedding_dimension matches the model
    emb_model = get_embedding_model()
    actual_dim = settings.embedding_dimension
    if emb_model is not None:
        try:
            actual_dim = emb_model.get_sentence_embedding_dimension() or actual_dim
        except Exception:
            pass

    async with async_session_factory() as session:
        result = await session.execute(
            select(DocumentChunk)
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(Document.status == "indexed")
        )
        active_chunks = list(result.scalars().all())
        active_uuids = {c.chunk_id for c in active_chunks}

        # Check if FAISS index dimension mismatches the active embedding model
        if faiss_idx.index is not None and faiss_idx.index.d != actual_dim:
            import faiss as _faiss
            logger.warning(
                f"FAISS dimension mismatch (index={faiss_idx.index.d}, model={actual_dim}). "
                f"Recreating FAISS index and re-embedding {len(active_chunks)} chunks..."
            )
            faiss_idx.dimension = actual_dim
            faiss_idx.index = _faiss.IndexIDMap2(_faiss.IndexFlatIP(actual_dim))
            faiss_idx.id_to_chunk_uuid = {}
            faiss_idx.chunk_uuid_to_id = {}
            faiss_idx._next_id = 1
            faiss_idx.save()

        # 1. Remove orphaned vectors from FAISS
        orphaned_uuids = [
            uid for uid in list(faiss_idx.chunk_uuid_to_id.keys()) if uid not in active_uuids
        ]
        if orphaned_uuids:
            removed = faiss_idx.remove_by_chunk_uuids(orphaned_uuids)
            logger.info(f"FAISS sync: removed {removed} orphaned vectors.")

        # 2. Index any missing active DB chunks into FAISS
        missing_chunks = [c for c in active_chunks if c.chunk_id not in faiss_idx.chunk_uuid_to_id]
        if missing_chunks:
            logger.info(f"FAISS sync: adding {len(missing_chunks)} unindexed active chunks to FAISS...")
            embedder = MultilingualEmbedder()
            texts = [c.content for c in missing_chunks]
            uuids = [c.chunk_id for c in missing_chunks]
            vectors = embedder.embed_texts(texts)
            assigned_ids = faiss_idx.add_vectors(vectors, uuids)
            for chunk_obj, f_id in zip(missing_chunks, assigned_ids):
                chunk_obj.faiss_index_id = f_id
            await session.commit()
            logger.info(f"FAISS sync complete. Total vectors: {faiss_idx.total_vectors}")


async def rebuild_bm25_index():
    """Rebuild BM25 index strictly from chunks of indexed documents in the database."""
    from rank_bm25 import BM25Okapi
    from sqlalchemy import select
    from app.database.engine import async_session_factory
    from app.database.models import Document, DocumentChunk

    async with async_session_factory() as session:
        result = await session.execute(
            select(DocumentChunk.chunk_id, DocumentChunk.content)
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(Document.status == "indexed")
        )
        rows = result.all()

    if not rows:
        set_bm25_index(None, [])
        logger.info("No indexed chunks in database – BM25 index empty")
        return

    corpus_ids = [row[0] for row in rows]
    tokenized = [indic_tokenize(row[1]) for row in rows]
    bm25 = BM25Okapi(tokenized)
    set_bm25_index(bm25, corpus_ids)
    logger.info(f"BM25 index rebuilt with {len(corpus_ids)} chunks from indexed documents")


async def shutdown_services():
    """Called during FastAPI lifespan shutdown."""
    faiss_idx = get_faiss_index()
    if faiss_idx:
        faiss_idx.save()
    logger.info("Services shut down gracefully")
