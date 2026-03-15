"""Tests for the arq task worker and enqueue_task fallback logic."""

import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import src.worker as worker_module

# Ensure arq can be imported even if not installed (mocked for tests)
if "arq" not in sys.modules:
    _mock_arq = MagicMock()
    _mock_arq.connections = MagicMock()
    sys.modules.setdefault("arq", _mock_arq)
    sys.modules.setdefault("arq.connections", _mock_arq.connections)


@pytest.fixture(autouse=True)
def _reset_pool():
    """Ensure _redis_pool is None before/after each test."""
    worker_module._redis_pool = None
    yield
    worker_module._redis_pool = None


class TestEnqueueTaskFallback:
    @pytest.mark.asyncio
    async def test_falls_back_to_background_tasks_when_redis_disabled(self):
        """When _redis_pool is None, enqueue_task uses BackgroundTasks."""
        bg = MagicMock()
        fallback = AsyncMock()

        await worker_module.enqueue_task(
            "parse_document", fallback, bg, "/tmp/file.pdf", "doc-123"
        )

        bg.add_task.assert_called_once_with(fallback, "/tmp/file.pdf", "doc-123")

    @pytest.mark.asyncio
    async def test_enqueues_to_redis_when_pool_available(self):
        """When _redis_pool is set, enqueue_task dispatches via arq."""
        mock_pool = AsyncMock()
        worker_module._redis_pool = mock_pool

        bg = MagicMock()
        fallback = AsyncMock()

        await worker_module.enqueue_task(
            "parse_document", fallback, bg, "/tmp/file.pdf", "doc-123"
        )

        mock_pool.enqueue_job.assert_called_once_with(
            "parse_document", "/tmp/file.pdf", "doc-123"
        )
        bg.add_task.assert_not_called()

    @pytest.mark.asyncio
    async def test_falls_back_when_redis_enqueue_fails(self):
        """When Redis enqueue raises, falls back to BackgroundTasks."""
        mock_pool = AsyncMock()
        mock_pool.enqueue_job.side_effect = ConnectionError("Redis down")
        worker_module._redis_pool = mock_pool

        bg = MagicMock()
        fallback = AsyncMock()

        await worker_module.enqueue_task(
            "parse_document", fallback, bg, "/tmp/file.pdf", "doc-123"
        )

        bg.add_task.assert_called_once_with(fallback, "/tmp/file.pdf", "doc-123")


class TestInitRedisPool:
    @pytest.mark.asyncio
    async def test_skips_when_disabled(self):
        """init_redis_pool does nothing when task_queue_enabled=False."""
        mock_settings = MagicMock()
        mock_settings.task_queue_enabled = False

        with patch("src.worker.get_settings", return_value=mock_settings):
            await worker_module.init_redis_pool()

        assert worker_module._redis_pool is None

    @pytest.mark.asyncio
    async def test_handles_connection_failure_gracefully(self):
        """init_redis_pool catches exceptions and leaves pool as None."""
        mock_settings = MagicMock()
        mock_settings.task_queue_enabled = True
        mock_settings.redis_url = "redis://nonexistent:6379"

        mock_create_pool = AsyncMock(side_effect=ConnectionError("no Redis"))
        mock_arq = MagicMock()
        mock_arq.create_pool = mock_create_pool
        mock_arq.connections.RedisSettings.from_dsn.return_value = MagicMock()

        with patch("src.worker.get_settings", return_value=mock_settings), \
             patch.dict(sys.modules, {"arq": mock_arq, "arq.connections": mock_arq.connections}):
            await worker_module.init_redis_pool()

        assert worker_module._redis_pool is None
