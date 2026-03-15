"""
Circuit breaker mixin for LLM clients.

Opens after consecutive failures to prevent cascading timeouts.
Half-open state after cooldown allows a single retry attempt.
"""

import logging
import time

logger = logging.getLogger(__name__)


class CircuitBreakerMixin:
    """Mixin that adds circuit-breaker behaviour to an LLM client."""

    _circuit_open: bool = False
    _circuit_open_until: float = 0.0
    _consecutive_failures: int = 0
    _CIRCUIT_THRESHOLD: int = 5
    _CIRCUIT_COOLDOWN: float = 60.0  # seconds

    def _check_circuit(self) -> None:
        """Raise if the circuit is open (too many recent failures)."""
        if self._circuit_open:
            if time.time() < self._circuit_open_until:
                raise RuntimeError(
                    "Circuit breaker OPEN — too many consecutive LLM failures. "
                    f"Will retry after {int(self._circuit_open_until - time.time())}s cooldown."
                )
            # Cooldown expired → half-open (allow one attempt)
            self._circuit_open = False
            logger.info("Circuit breaker entering half-open state")

    def _record_failure(self) -> None:
        """Record a failed request; open circuit if threshold reached."""
        self._consecutive_failures += 1
        if self._consecutive_failures >= self._CIRCUIT_THRESHOLD:
            self._circuit_open = True
            self._circuit_open_until = time.time() + self._CIRCUIT_COOLDOWN
            logger.error(
                f"Circuit breaker OPENED after {self._consecutive_failures} "
                f"consecutive failures — cooldown {self._CIRCUIT_COOLDOWN}s"
            )

    def _record_success(self) -> None:
        """Reset failure counter on a successful request."""
        self._consecutive_failures = 0
