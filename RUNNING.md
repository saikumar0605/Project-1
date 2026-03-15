# Running the Project

Two ways to run:
- **Docker** — easiest, one command (recommended)
- **Local** — run directly with Python, good for development

---

## Prerequisites

| Tool | Download |
|---|---|
| Git | https://git-scm.com |
| Docker Desktop | https://docker.com/products/docker-desktop |
| Python 3.11+ (local only) | https://python.org/downloads |

You also need a free Groq API key from https://console.groq.com

---

# Option A — Docker (Recommended)

### Step 1 — Clone

```bash
git clone <repo-url>
cd document-processor
```

### Step 2 — Copy the env file

**Windows CMD:**
```cmd
copy .env.example .env
```
**Windows PowerShell / Unix / macOS:**
```bash
cp .env.example .env
```

Edit `.env` and set your `GROQ_API_KEY`.

### Step 3 — Start everything

```bash
docker compose up -d
```

This does all of the following automatically:
- Builds the backend image
- Seeds default extraction schemas
- Starts the FastAPI app on port **8045**

### Step 4 — Watch the logs (wait for ready)

```bash
docker compose logs -f backend
```

Wait until you see:
```
Application startup complete.
```
Press `Ctrl+C` to exit the log view. The app keeps running in the background.

### Done — open the app

**http://localhost:8045**

---

### Docker — useful commands

```bash
# Stop everything
docker compose down

# See what's running
docker compose ps

# View backend logs
docker compose logs -f backend

# Full reset (deletes all data, uploaded files, DB)
docker compose down -v
```

---

# Option B — Local (Python directly)

### Step 1 — Clone

```bash
git clone <repo-url>
cd document-processor
```

### Step 2 — Copy the env file

**Windows CMD:**
```cmd
copy .env.example .env
```
**Windows PowerShell / Unix / macOS:**
```bash
cp .env.example .env
```

### Step 3 — Install packages

```bash
pip install -r requirements.txt
```

### Step 4 — Start the server

```bash
uvicorn src.main:app --host 0.0.0.0 --port 8045 --reload
```

Open **http://localhost:8045** → go to **Settings** → paste your Groq API key.

> Schemas are seeded automatically on first startup. No manual seeding needed.

> Note: `--host 0.0.0.0` is the bind address (means "accept connections on all interfaces").
> Always open the app in your browser using `localhost`, not `0.0.0.0`.

---

# Manual Testing Guide

Once the app is running (either Docker or Local), test it step by step.

---

## 1. Check the app is healthy

Open in your browser:
```
http://localhost:8045/health
```

Expected response:
```json
{
  "status": "healthy",
  "database": "connected",
  "llm_backend": "groq",
  "llm_model": "llama-3.3-70b-versatile",
  "llm_healthy": true
}
```

If `llm_healthy` is `false`, check your Groq API key in Settings or `.env`.

---

## 2. Check schemas are loaded

Open in browser:
```
http://localhost:8045/api/v1/schemas
```

You should see 7 schemas: `auto_extract`, `invoice`, `contract`, `resume`, `medical_record`, `receipt`, `other`.

---

## 3. Use the Web UI

Open **http://localhost:8045**

**Upload a document:**
1. Optionally select a document type (or leave on Auto-Detect)
2. Choose a PDF, DOCX, or text file
3. Click Upload — the pipeline runs automatically:
   `uploading` → `parsing` → `extracting` → `done`

---

## 4. Use the API directly (Swagger UI)

Open **http://localhost:8045/api/docs**

This is an interactive page where you can call every endpoint from the browser.

**Test flow in Swagger:**

1. `POST /api/v1/documents/upload` — upload a file
   - Click **Try it out** → choose a file → **Execute**
   - Copy the `id` from the response

2. `GET /api/v1/documents/{id}` — paste the id, check status
   - Keep refreshing until status is `parsed`

3. `POST /api/v1/extract/{id}` — trigger extraction
   - Paste the same id → **Execute**

4. `GET /api/v1/extract/{id}/results` — get the extracted fields
   - Paste the same id → **Execute**

---

## 5. Run automated tests

```bash
pytest tests/ -v
```

---

# Common Errors

| Error | Fix |
|---|---|
| `'cp' is not recognized` | Use `copy .env.example .env` on Windows CMD |
| `Activate.ps1 cannot be loaded` | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` in PowerShell |
| `llm_healthy: false` in health check | Check your Groq API key in Settings or `.env` |
| `ModuleNotFoundError: docling` | Run `pip install -r requirements.txt` |
| `ModuleNotFoundError: groq` | Run `pip install groq` |
| Port 8045 already in use | Run `uvicorn src.main:app --port 8046` |