"""
API Key authentication middleware.

When API_KEY_ENABLED=true, all /api/* routes require an X-API-Key header.
Health check, static files, and API docs are always accessible.
"""

import logging
import secrets

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from src.config import get_settings

logger = logging.getLogger(__name__)

# Auto-generated key for the current process (when API_KEY env var is empty)
_generated_key: str | None = None


def get_or_generate_api_key() -> str:
    """Return the configured API key, or auto-generate one for this session."""
    global _generated_key
    settings = get_settings()
    if settings.api_key:
        return settings.api_key
    if _generated_key is None:
        _generated_key = secrets.token_urlsafe(32)
    return _generated_key


class APIKeyMiddleware(BaseHTTPMiddleware):
    """Validates X-API-Key header on /api/* routes when auth is enabled."""

    EXEMPT_PATHS = {"/health", "/api/docs", "/api/redoc", "/api/openapi.json"}

    async def dispatch(self, request: Request, call_next):
        settings = get_settings()
        if not settings.api_key_enabled:
            return await call_next(request)

        path = request.url.path

        # Skip auth for exempt paths and non-API routes (static frontend)
        if path in self.EXEMPT_PATHS or not path.startswith("/api/"):
            return await call_next(request)

        api_key = request.headers.get("X-API-Key", "")
        expected_key = get_or_generate_api_key()

        if not api_key or not secrets.compare_digest(api_key, expected_key):
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid or missing API key"},
            )

        return await call_next(request)
