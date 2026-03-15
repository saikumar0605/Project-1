# Document Processor

AI-powered document processing with open-source LLMs.
Upload PDFs, DOCX, or text files — extract structured fields automatically using Groq.

No OpenAI. No subscriptions.

---

## Features

- **Auto-Detect Extraction** — Upload any document, LLM detects the type and extracts all relevant fields automatically
- **Schema-Driven Mode** — Optionally select a document type (Invoice, Resume, etc.) for targeted extraction
- **Fast PDF Parsing** — PyMuPDF for near-instant text extraction from PDFs
- **Few-Shot Prompting** — Hardcoded + dynamic examples for high accuracy
- **Duplicate Detection** — Same file uploaded again returns cached results instantly
- **Groq API Key Persistence** — Enter once in Settings, saved to `.env` permanently
- **Web UI** — Clean single-page app (Alpine.js + Tailwind CSS)
- **Docker Compose** — One-command deployment

---

## Quick Start (Local Dev)

**Requirements:** Python 3.11+, a free [Groq API key](https://console.groq.com)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure
cp .env.example .env

# 3. Start
uvicorn src.main:app --reload --port 8045
```

Open http://localhost:8045 → go to **Settings** → paste your Groq API key.

> Schemas are seeded automatically on first startup.

---

## Quick Start (Docker)

```bash
# 1. Clone
git clone <repo-url>
cd document-processor

# 2. Configure
cp .env.example .env
# Edit .env and set GROQ_API_KEY

# 3. Start
docker compose up -d

# 4. Open
open http://localhost:8045
```

---

## How It Works

1. **Upload** — Drop a PDF, DOCX, TXT, or MD file (up to 10 MB)
2. **Parse** — PyMuPDF extracts text from PDFs instantly; Docling handles DOCX
3. **Extract** — LLM analyzes the text and returns structured JSON fields
4. **View** — Results shown with per-field confidence scores

In **Auto-Detect** mode (default), the LLM identifies the document type and extracts all relevant fields. In **Schema mode**, you select a document type and the LLM extracts only the predefined fields.

---

## API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | System + LLM backend health |
| `/api/v1/documents/upload` | POST | Upload document (auto-detect or with schema_id) |
| `/api/v1/documents` | GET | List documents (paginated) |
| `/api/v1/documents/{id}` | GET | Document details |
| `/api/v1/documents/{id}` | DELETE | Delete document and file |
| `/api/v1/extract/{id}` | POST | Trigger LLM extraction |
| `/api/v1/extract/{id}/results` | GET | Get extraction results |
| `/api/v1/schemas` | GET | List document schemas |
| `/api/v1/schemas` | POST | Create custom schema |
| `/api/v1/settings` | GET | Current backend config |
| `/api/v1/settings/groq-key` | POST | Update Groq API key |
| `/api/docs` | GET | Swagger UI |

---

## Supported Document Types

| Type | Fields Extracted |
|---|---|
| **Auto-Detect** | LLM identifies the type and extracts all relevant fields |
| Invoice | Invoice number, date, vendor, client, subtotal, tax, total, due date, currency |
| Contract | Title, effective/termination dates, parties, value, currency, jurisdiction |
| Resume | Name, email, phone, location, employer, education, skills |
| Medical Record | Patient, DOB, MRN, visit date, physician, diagnosis, ICD code, medications |
| Receipt | Merchant, date, total, tax, payment method, currency |
| Other | Title, date, author, reference, summary |

Custom schemas can be added via `POST /api/v1/schemas`.

---

## Project Structure

```
src/
├── main.py                # FastAPI app entry point
├── config.py              # Pydantic Settings (env vars)
├── schemas_registry.py    # Single source of truth for extraction schemas
├── auth.py                # Optional API key middleware
├── worker.py              # Background task queue (arq/Redis optional)
├── api/
│   ├── documents.py       # Upload / list / delete endpoints
│   ├── extract.py         # LLM extraction endpoints
│   ├── schemas_api.py     # Schema CRUD
│   └── settings_api.py    # Groq API key management
├── extraction/
│   ├── extractor.py       # Async extraction engine
│   ├── prompt_builder.py  # Few-shot prompt templates
│   ├── validator.py       # Field validation (type + cross-field rules)
│   └── json_parser.py     # JSON repair for LLM output
├── parsing/
│   └── simple_parser.py   # PyMuPDF (PDF) + Docling (DOCX) + plaintext
├── serving/
│   ├── model_router.py    # Groq LLM client routing
│   ├── groq_client.py     # Async Groq SDK client
│   ├── llm_response.py    # Unified LLM response model
│   └── circuit_breaker.py # Circuit breaker for LLM backend
├── models/
│   ├── database.py        # SQLAlchemy ORM models + SQLite setup
│   └── schemas.py         # Pydantic request/response schemas
└── static/                # Frontend SPA
    ├── index.html
    ├── css/app.css
    └── js/
        ├── app.js         # Alpine.js application
        ├── api.js         # API client wrappers
        └── utils.js       # Formatting helpers

scripts/
└── seed_schemas.py        # Seed default document schemas

tests/                     # Unit + integration tests
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI, Python 3.11+ |
| Frontend | Alpine.js, Tailwind CSS |
| Database | SQLite + aiosqlite (async, WAL mode) |
| PDF Parsing | PyMuPDF (text PDFs), Docling (DOCX) |
| LLM | Groq — `llama-3.3-70b-versatile` |
| Task Queue | arq + Redis (optional, falls back to in-process) |

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `GROQ_API_KEY` | _(empty)_ | Groq API key (set via Settings UI or `.env`) |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Groq model name |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/docprocessor.db` | Async DB connection |
| `UPLOAD_DIR` | `./uploads` | File upload directory |
| `EXTRACTION_TEMPERATURE` | `0.0` | LLM temperature (0 = deterministic) |

---

## Development Commands

```bash
make install       # Install dependencies
make dev           # Start with hot-reload
make test          # Run tests
make test-cov      # Tests with coverage
make lint          # Ruff linter
make seed          # Seed schemas
make docker-up     # Docker deployment
make docker-down   # Stop containers
make docker-logs   # Tail logs
```

---

## License

MIT