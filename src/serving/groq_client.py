"""
Async Groq client using the official Groq Python SDK.
Uses JSON mode for structured extraction output.
Includes retry with exponential backoff and circuit-breaker protection.
"""

import logging

from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception,
    before_sleep_log,
)

from .circuit_breaker import CircuitBreakerMixin
from .llm_response import LLMResponse

logger = logging.getLogger(__name__)


def _is_retryable(exc: BaseException) -> bool:
    """Only retry on transient Groq errors — fail fast on everything else."""
    try:
        from groq import RateLimitError, APIConnectionError, APITimeoutError, InternalServerError
        return isinstance(exc, (RateLimitError, APIConnectionError, APITimeoutError, InternalServerError))
    except ImportError:
        return False


class GroqClient(CircuitBreakerMixin):
    """Async LLM client for Groq's cloud inference API."""

    def __init__(self, api_key: str, model: str, temperature: float = 0.0):
        try:
            from groq import AsyncGroq
        except ImportError as exc:
            raise ImportError(
                "The 'groq' package is required for the Groq backend. "
                "Install it with: pip install groq"
            ) from exc
        # Allow empty key — health_check returns False, complete raises a clear error.
        # This lets the app start without a key and show the Settings page first.
        self._api_key_set = bool(api_key.strip())
        self.client = AsyncGroq(api_key=api_key or "not-configured", timeout=30.0)
        self.model = model
        self.temperature = temperature

    async def complete(
        self,
        prompt: str,
        json_schema: dict | None = None,
        system: str | None = None,
    ) -> LLMResponse:
        """
        Send a chat completion request to Groq with retry and circuit-breaker.

        Args:
            prompt: The user prompt (document text).
            json_schema: If provided, enables JSON mode.
            system: Optional system message (schema + rules).

        Returns:
            LLMResponse with text, token usage, and logprobs.
        """
        if not self._api_key_set:
            raise RuntimeError(
                "Groq API key is not configured. "
                "Go to Settings and enter your key."
            )

        self._check_circuit()
        try:
            result = await self._complete_with_retry(prompt, json_schema, system)
            self._record_success()
            return result
        except Exception:
            self._record_failure()
            raise

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=1, max=4),
        retry=retry_if_exception(_is_retryable),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    async def _complete_with_retry(
        self,
        prompt: str,
        json_schema: dict | None = None,
        system: str | None = None,
    ) -> LLMResponse:
        """Inner method wrapped with tenacity retry."""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        kwargs: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": 1024,
        }

        if json_schema:
            kwargs["response_format"] = {"type": "json_object"}

        response = await self.client.chat.completions.create(**kwargs)
        tokens_used = 0
        if response.usage:
            tokens_used = response.usage.total_tokens or 0
        return LLMResponse(
            text=response.choices[0].message.content,
            tokens_used=tokens_used,
        )

    async def health_check(self) -> bool:
        """Return True if Groq API is reachable with the current key."""
        if not self._api_key_set:
            return False
        try:
            await self.client.models.list()
            return True
        except Exception:
            return False