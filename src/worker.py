"""
arq task worker — optional Redis-backed task queue.

When TASK_QUEUE_ENABLED=true and Redis is reachable, background tasks
(document parsing, extraction) are dispatched to a persistent arq worker
process with automatic retries.

When disabled or when Redis is unavailable, tasks fall back transparently
to FastAPI's BackgroundTasks (in-process, no persistence).

Start the worker:
    arq src.worker.WorkerSettings
"""

import logging
from typing import Any, Callable, Coroutine

from src.config import get_settings

logger = logging.getLogger(__name__)

# Module-level Redis pool — initialized on startup, closed on shutdown.
_redis_pool = None


async def init_redis_pool() -> None:
    """Connect to Redis and cache the arq pool.  Called during app startup."""
    global _redis_pool
    settings = get_settings()

    if not settings.task_queue_enabled:
        logger.info("Task queue disabled — using in-process BackgroundTasks")
        return

    try:
        from arq import create_pool
        from arq.connections import RedisSettings

        redis_settings = RedisSettings.from_dsn(settings.redis_url)
        _redis_pool = await create_pool(redis_settings)
        logger.info(f"arq Redis pool connected: {settings.redis_url}")
    except Exception as e:
        logger.warning(f"Could not connect to Redis ({e}) — falling back to BackgroundTasks")
        _redis_pool = None


async def close_redis_pool() -> None:
    """Close the arq Redis pool.  Called during app shutdown."""
    global _redis_pool
    if _redis_pool is not None:
        _redis_pool.close()
        await _redis_pool.wait_closed()
        _redis_pool = None
        logger.info("arq Redis pool closed")


async def enqueue_task(
    task_name: str,
    fallback_fn: Callable[..., Coroutine],
    background_tasks: Any,
    *args: Any,
    **kwargs: Any,
) -> None:
    """
    Dispatch a background task.

    If Redis is connected, enqueue via arq for persistence + retries.
    Otherwise, fall back to FastAPI BackgroundTasks (in-process).
    """
    if _redis_pool is not None:
        try:
            await _redis_pool.enqueue_job(task_name, *args, **kwargs)
            logger.info(f"Task '{task_name}' enqueued to Redis")
            return
        except Exception as e:
            logger.warning(f"Redis enqueue failed ({e}) — falling back to BackgroundTasks")

    # Fallback: run in-process
    background_tasks.add_task(fallback_fn, *args, **kwargs)
    logger.debug(f"Task '{task_name}' dispatched via BackgroundTasks (in-process)")


# ── arq task functions (executed by the worker process) ─────────────────────


async def parse_document(ctx: dict, file_path: str, doc_id: str) -> None:
    """arq task: parse an uploaded document."""
    from src.api.documents import _parse_document_background
    await _parse_document_background(file_path, doc_id)


async def extract_document(ctx: dict, doc_id: str) -> None:
    """arq task: run LLM extraction on a parsed document."""
    from src.api.extract import _extract_background_task
    await _extract_background_task(doc_id)


# ── arq WorkerSettings ─────────────────────────────────────────────────────


class WorkerSettings:
    """Configuration for the arq worker process (``arq src.worker.WorkerSettings``)."""

    functions = [parse_document, extract_document]

    max_jobs = 4
    job_timeout = 300  # 5 minutes per task
    max_tries = 3

    @staticmethod
    def redis_settings():
        from arq.connections import RedisSettings
        settings = get_settings()
        return RedisSettings.from_dsn(settings.redis_url)
