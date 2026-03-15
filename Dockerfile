# ============================================================
# Document Processor — Dockerfile
# ============================================================
FROM python:3.11-slim

# System dependencies
# libgomp1: required by Docling/PyMuPDF (OpenMP)
# gcc: required for some Python package builds
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies (layer cached unless requirements change)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY src/ src/
COPY scripts/ scripts/
COPY pyproject.toml .

# Create runtime directories
RUN mkdir -p uploads data

# Expose FastAPI port
EXPOSE 8045

# Run FastAPI backend
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8045"]