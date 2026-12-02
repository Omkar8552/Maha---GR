"""
GR Sarthi – System Health & Component Status Check Endpoint.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import get_embedding_model, get_faiss_index, get_gemini_model
from app.database.engine import get_session

router = APIRouter(prefix="/api/health", tags=["Health"])


@router.get("")
async def health_check(session: AsyncSession = Depends(get_session)):
    """Check database, vector index, embedding model, and Gemini status."""
    db_ok = False
    try:
        await session.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        pass

    faiss_idx = get_faiss_index()
    faiss_ok = faiss_idx is not None
    total_vectors = faiss_idx.total_vectors if faiss_ok else 0

    embedder_ok = get_embedding_model() is not None
    gemini_ok = get_gemini_model() is not None

    return {
        "status": "healthy" if db_ok and faiss_ok and embedder_ok else "degraded",
        "components": {
            "database": "online" if db_ok else "offline",
            "faiss_index": f"online ({total_vectors} vectors)" if faiss_ok else "offline",
            "embedding_model": settings.embedding_model if embedder_ok else "offline",
            "gemini_api": f"configured ({settings.gemini_model})" if gemini_ok else "unconfigured (offline fallback active)",
        },
        "version": "1.0.0",
        "app_name": "GR SARTHI – Maharashtra Government Resolution Intelligence Platform",
    }
