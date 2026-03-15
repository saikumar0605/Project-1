"""
Model Router — dispatches LLM requests to the Groq cloud backend.

The Groq API key can be set via .env or at runtime via the Settings API.
"""

import logging

from src.config import get_settings
from .llm_response import LLMResponse

logger = logging.getLogger(__name__)

# Runtime override — set via the settings API without restarting the server
_runtime_groq_key: str | None = None


def set_groq_api_key(key: str) -> None:
    """Update the Groq API key at runtime and reset the router singleton."""
    global _runtime_groq_key, _router
    _runtime_groq_key = key.strip()
    _router = None  # Force re-creation with the new key


def get_runtime_groq_key() -> str:
    """Return the in-memory Groq key override (empty string if not set)."""
    return _runtime_groq_key or ""


class ModelRouter:
    """Routes completion requests to the Groq LLM backend."""

    def __init__(self):
        from .groq_client import GroqClient

        settings = get_settings()
        self.backend = "groq"
        self.settings = settings

        api_key = _runtime_groq_key or settings.groq_api_key
        self._client = GroqClient(
            api_key=api_key,
            model=settings.groq_model,
            temperature=settings.extraction_temperature,
        )
        logger.info(f"ModelRouter using Groq backend: {settings.groq_model}")

    async def complete(
        self,
        prompt: str,
        json_schema: dict | None = None,
        system: str | None = None,
    ) -> LLMResponse:
        """Send a prompt to Groq and return a structured response."""
        return await self._client.complete(prompt, json_schema, system)

    async def health_check(self) -> dict:
        """Check Groq connectivity and return status dict."""
        is_healthy = await self._client.health_check()
        return {
            "backend": "groq",
            "healthy": is_healthy,
            "model": self.settings.groq_model,
        }

    @property
    def active_model(self) -> str:
        """Return the name of the currently active model."""
        return self.settings.groq_model


# Module-level singleton — initialized once on first use
_router: ModelRouter | None = None


def get_model_router() -> ModelRouter:
    """Return the cached ModelRouter singleton."""
    global _router
    if _router is None:
        _router = ModelRouter()
    return _router