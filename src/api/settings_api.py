"""
Settings API — read and update Groq LLM configuration.

Endpoints:
  GET  /api/v1/settings          — current model, key status
  POST /api/v1/settings/groq-key — update Groq API key at runtime
"""

import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.config import get_settings
from src.serving.model_router import (
    get_runtime_groq_key,
    set_groq_api_key,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/settings", tags=["settings"])

_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


def _persist_env_var(key: str, value: str) -> None:
    """Update a key in the .env file, or append it if missing."""
    if not _ENV_PATH.exists():
        _ENV_PATH.write_text(f"{key}={value}\n")
        return

    lines = _ENV_PATH.read_text().splitlines(keepends=True)
    found = False
    for i, line in enumerate(lines):
        if line.startswith(f"{key}="):
            lines[i] = f"{key}={value}\n"
            found = True
            break
    if not found:
        lines.append(f"{key}={value}\n")
    _ENV_PATH.write_text("".join(lines))


# ── Response / request models ────────────────────────────────────────────────

class SettingsResponse(BaseModel):
    backend: str
    groq_model: str
    groq_key_set: bool


class GroqKeyRequest(BaseModel):
    api_key: str


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get("", response_model=SettingsResponse)
async def get_settings_endpoint():
    """Return current LLM backend configuration."""
    s = get_settings()
    effective_key = get_runtime_groq_key() or s.groq_api_key
    return SettingsResponse(
        backend="groq",
        groq_model=s.groq_model,
        groq_key_set=bool(effective_key),
    )


@router.post("/groq-key")
async def update_groq_key(body: GroqKeyRequest):
    """
    Validate and save the Groq API key.
    Sets the key in memory, validates against Groq API, and persists to .env.
    """
    if not body.api_key.strip():
        raise HTTPException(status_code=422, detail="api_key must not be empty")

    # Temporarily apply the key so ModelRouter picks it up
    set_groq_api_key(body.api_key)

    # Validate by pinging the Groq API with the new key
    from src.serving.model_router import get_model_router
    router_instance = get_model_router()
    is_healthy = await router_instance._client.health_check()

    if not is_healthy:
        # Revert — don't keep an invalid key
        set_groq_api_key("")
        raise HTTPException(
            status_code=400,
            detail="Could not connect to Groq with this API key. Please check the key and try again.",
        )

    # Persist to .env so it survives server restarts
    _persist_env_var("GROQ_API_KEY", body.api_key.strip())

    logger.info("Groq API key validated and persisted to .env")
    return {"status": "ok", "message": "Groq API key validated and saved"}