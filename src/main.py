"""
Document Processor — FastAPI Application Entry Point.

This module initializes the FastAPI application with:
- CORS middleware
- Database connection lifecycle
- All API route modules
- Health check endpoint with LLM backend status
- Static file serving (HTML/CSS/JS frontend at /)
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src.config import get_settings
from src.models.database import init_db
from src.models.schemas import HealthCheck

from src.schemas_registry import DEFAULT_SCHEMAS


async def _seed_default_schemas() -> None:
    """Insert built-in schemas the first time the server starts (idempotent)."""
    from sqlalchemy.future import select
    from src.models.database import async_session_maker, ExtractionSchema

    async with async_session_maker() as session:
        result = await session.execute(select(ExtractionSchema))
        existing_types = {s.document_type for s in result.scalars().all()}

        added = 0
        for data in DEFAULT_SCHEMAS:
            if data["document_type"] not in existing_types:
                session.add(ExtractionSchema(**data))
                added += 1

        if added:
            await session.commit()
            print(f"  Seeded {added} default extraction schema(s)")


# ============================================================
# Lightweight Schema Migrations
# ============================================================

async def _run_migrations() -> None:
    """Apply incremental schema changes for existing databases (idempotent)."""
    from sqlalchemy import text as sa_text
    from src.models.database import get_async_engine

    engine = get_async_engine()
    async with engine.begin() as conn:
        # Migration 1: Add file_hash column to documents (for deduplication)
        try:
            await conn.execute(sa_text("ALTER TABLE documents ADD COLUMN file_hash VARCHAR(64)"))
            await conn.execute(sa_text("CREATE INDEX IF NOT EXISTS idx_documents_hash ON documents(file_hash)"))
            logger.info("Migration: added file_hash column to documents")
        except Exception:
            pass  # Column already exists


# ============================================================
# Application Lifecycle
# ============================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    settings = get_settings()

    # Ensure runtime directories exist
    settings.upload_path
    settings.data_path

    # Initialize database tables
    await init_db()

    # Run lightweight schema migrations for existing databases
    await _run_migrations()

    # Seed built-in extraction schemas (only inserts if not already present)
    await _seed_default_schemas()

    print("Document Processor backend started")
    print(f"  Groq model:        {settings.groq_model}")
    print(f"  Upload dir:        {settings.upload_dir}")
    print(f"  Database:          {settings.database_url_sync}")

    if settings.api_key_enabled:
        from src.auth import get_or_generate_api_key
        key = get_or_generate_api_key()
        print("  API key auth:      ENABLED")
        if not settings.api_key:
            print(f"  Auto-generated key: {key}")
    else:
        print("  API key auth:      DISABLED")

    # Initialize Redis-backed task queue (optional)
    from src.worker import init_redis_pool, close_redis_pool
    await init_redis_pool()

    yield

    await close_redis_pool()
    print("Document Processor backend shutting down")


# ============================================================
# Create FastAPI App
# ============================================================

app = FastAPI(
    title="Document Processor API",
    description=(
        "AI-powered document processing with open-source LLMs. "
        "Extract structured data from contracts, invoices, resumes, and more."
    ),
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

# CORS — configurable via CORS_ALLOWED_ORIGINS env var
_settings = get_settings()
_cors_origins = [o.strip() for o in _settings.cors_allowed_origins.split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*", "X-API-Key"],
)

# API Key authentication (optional, controlled by API_KEY_ENABLED)
from src.auth import APIKeyMiddleware  # noqa: E402
app.add_middleware(APIKeyMiddleware)


# ============================================================
# Health Check
# ============================================================

@app.get("/health", response_model=HealthCheck, tags=["system"])
async def health_check():
    """Check API, database, and LLM backend health."""
    try:
        from src.serving.model_router import get_model_router
        router = get_model_router()
        backend_health = await router.health_check()
    except Exception as exc:
        # No API key configured yet or other startup issue — return unhealthy, not 500
        settings = get_settings()
        backend_health = {
            "backend": "groq",
            "healthy": False,
            "model": settings.groq_model,
        }
        logger.warning(f"Health check: LLM backend not ready — {exc}")

    return HealthCheck(
        status="healthy",
        database="connected",
        llm_backend=backend_health["backend"],
        llm_model=backend_health["model"],
        llm_healthy=backend_health["healthy"],
        version="2.0.0",
        timestamp=datetime.utcnow(),
    )


# ============================================================
# API Routes
# ============================================================

from src.api.documents import router as documents_router
from src.api.extract import router as extract_router
from src.api.schemas_api import router as schemas_router
from src.api.settings_api import router as settings_router

app.include_router(documents_router)
app.include_router(extract_router)
app.include_router(schemas_router)
app.include_router(settings_router)


# ============================================================
# Static Frontend (HTML/CSS/JS)
# Mounted LAST — catches all non-API paths and serves index.html
# Phase 4 creates the files in src/static/
# ============================================================

_static_dir = Path(__file__).parent / "static"
if _static_dir.exists():
    app.mount("/", StaticFiles(directory=str(_static_dir), html=True), name="frontend")
else:
    @app.get("/", tags=["system"])
    async def root():
        """Fallback root endpoint when static frontend is not yet built."""
        return {
            "message": "Document Processor API v2.0",
            "api_docs": "/api/docs",
            "health": "/health",
        }