"""Structured response from LLM clients."""

from dataclasses import dataclass


@dataclass(frozen=True)
class LLMResponse:
    """Unified response returned by the Groq LLM client."""

    text: str
    tokens_used: int = 0
    cost_usd: float = 0.0
    logprobs: list[dict] | None = None
