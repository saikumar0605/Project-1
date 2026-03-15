# Document Processor — Developer Makefile
# Usage: make <target>

.PHONY: help install dev seed test lint docker-up docker-down docker-logs clean

# ── Default target ─────────────────────────────────────────────────────────────
help:
	@echo ""
	@echo "  Document Processor — Available commands"
	@echo ""
	@echo "  Setup"
	@echo "    make install        Install Python dependencies"
	@echo "    make seed           Seed database with default extraction schemas"
	@echo ""
	@echo "  Development"
	@echo "    make dev            Start FastAPI with auto-reload"
	@echo ""
	@echo "  Testing"
	@echo "    make test           Run all unit tests"
	@echo "    make test-cov       Run tests with coverage report"
	@echo "    make lint           Run ruff linter"
	@echo ""
	@echo "  Docker"
	@echo "    make docker-up      Start backend container"
	@echo "    make docker-down    Stop all containers"
	@echo "    make docker-logs    Tail backend logs"
	@echo "    make docker-reset   Remove containers and volumes (destructive!)"
	@echo ""

# ── Setup ──────────────────────────────────────────────────────────────────────
install:
	pip install -e ".[dev]"

seed:
	python scripts/seed_schemas.py

# ── Development ────────────────────────────────────────────────────────────────
dev:
	uvicorn src.main:app --host 0.0.0.0 --port 8045 --reload

# ── Testing ────────────────────────────────────────────────────────────────────
test:
	pytest tests/ -v

test-cov:
	pytest tests/ -v --cov=src --cov-report=term-missing --cov-report=html

lint:
	ruff check src/ tests/

# ── Docker ─────────────────────────────────────────────────────────────────────
docker-up:
	docker compose up -d --build
	@echo ""
	@echo "  Backend starting..."
	@echo "  App:      http://localhost:8045"
	@echo "  API Docs: http://localhost:8045/api/docs"
	@echo "  Health:   http://localhost:8045/health"
	@echo ""

docker-down:
	docker compose down

docker-logs:
	docker compose logs -f backend

docker-reset:
	@echo "WARNING: This will delete all containers, images, and data volumes."
	@read -p "Continue? [y/N] " confirm && [ "$$confirm" = "y" ]
	docker compose down -v --rmi local

# ── Cleanup ────────────────────────────────────────────────────────────────────
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "htmlcov" -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true