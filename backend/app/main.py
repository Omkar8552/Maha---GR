"""
GR SARTHI – Backend Application Entry Point.
FastAPI REST & SSE Service for Maharashtra Government Resolution Intelligence.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, chat, compare, documents, health, summarize, gr_portal
from app.core.config import settings
from app.core.dependencies import initialize_services, shutdown_services
from app.core.exceptions import GRSarthiError, generic_exception_handler, grsarthi_exception_handler
from app.database import crud
from app.database.engine import async_session_factory, close_db, init_db
from app.ingestion.pipeline import seed_sample_government_order

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("gr_sarthi")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle management."""
    logger.info("Initializing GR SARTHI backend services...")
    settings.ensure_directories()

    # Initialize database tables
    await init_db()
    logger.info("Database initialized.")

    # Warm up embeddings, FAISS, and Gemini
    await initialize_services()

    # Non-destructive migration: attach any legacy unowned rows to default user
    async with async_session_factory() as session:
        try:
            await crud.claim_legacy_records_for_default_user(session)
        except Exception as e:
            logger.warning(f"Could not migrate legacy records: {e}")

    # Automatically seed the sample government order (Mouje Golwadi) for default user
    async with async_session_factory() as session:
        try:
            await seed_sample_government_order(session)
        except Exception as e:
            logger.warning(f"Could not seed sample government order: {e}")

    logger.info("GR SARTHI backend is fully operational!")
    yield

    logger.info("Shutting down GR SARTHI backend services...")
    await shutdown_services()
    await close_db()
    logger.info("Services stopped.")


app = FastAPI(
    title="GR SARTHI API",
    description="AI-Powered Maharashtra Government Resolution Intelligence Platform",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register Exception Handlers
app.add_exception_handler(GRSarthiError, grsarthi_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)

# Include API Routers
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(documents.router)
app.include_router(summarize.router)
app.include_router(compare.router)
app.include_router(gr_portal.router)


@app.get("/")
async def root():
    return {
        "app": "GR SARTHI",
        "tagline": "शासन निर्णय आता समजणार सोप्या भाषेत",
        "description": "Maharashtra Government Resolution Intelligent Assistant",
        "docs": "/docs",
        "health": "/api/health",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.backend_host,
        port=settings.backend_port,
        reload=True,
    )
