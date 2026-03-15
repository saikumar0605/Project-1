-- ============================================================
-- PROJECT 3: Domain-Specific Document Processor
-- SQLite — Full Database Initialization
-- ============================================================
-- NOTE: Tables are auto-created by SQLAlchemy ORM (init_db).
-- This script is provided for reference and manual setup.

-- ============================================================
-- EXTRACTION SCHEMAS (defines what to extract per doc type)
-- ============================================================
CREATE TABLE IF NOT EXISTS extraction_schemas (
    id TEXT PRIMARY KEY,
    document_type TEXT UNIQUE NOT NULL,
    display_name TEXT NOT NULL,
    schema_definition TEXT NOT NULL,   -- JSON stored as TEXT
    extraction_prompt TEXT NOT NULL,
    validation_rules TEXT DEFAULT '[]', -- JSON stored as TEXT
    sample_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================
-- DOCUMENTS
-- ============================================================
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    file_type TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    page_count INTEGER,
    document_type TEXT REFERENCES extraction_schemas(document_type),
    classification_confidence REAL,
    raw_text TEXT,
    parsed_content TEXT,   -- JSON stored as TEXT
    status TEXT DEFAULT 'uploaded',
    processing_time_ms INTEGER,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);
CREATE INDEX IF NOT EXISTS idx_documents_type ON documents(document_type);

-- ============================================================
-- EXTRACTIONS
-- ============================================================
CREATE TABLE IF NOT EXISTS extractions (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    model_version TEXT NOT NULL,
    fields TEXT NOT NULL,   -- JSON stored as TEXT
    overall_confidence REAL,
    validation_passed INTEGER,  -- boolean as 0/1
    validation_errors TEXT DEFAULT '[]',
    tokens_used INTEGER,
    inference_time_ms INTEGER,
    cost_usd REAL,
    status TEXT DEFAULT 'pending',
    reviewed_by TEXT,
    reviewed_at TIMESTAMP,
    correction_notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_extractions_document ON extractions(document_id);
CREATE INDEX IF NOT EXISTS idx_extractions_status ON extractions(status);
CREATE INDEX IF NOT EXISTS idx_extractions_model ON extractions(model_version);

-- ============================================================
-- TRAINING SAMPLES
-- ============================================================
CREATE TABLE IF NOT EXISTS training_samples (
    id TEXT PRIMARY KEY,
    document_type TEXT NOT NULL REFERENCES extraction_schemas(document_type),
    input_text TEXT NOT NULL,
    expected_output TEXT NOT NULL,   -- JSON stored as TEXT
    source TEXT DEFAULT 'manual',
    document_id TEXT REFERENCES documents(id),
    is_test_set INTEGER DEFAULT 0,   -- boolean as 0/1
    is_active INTEGER DEFAULT 1,
    quality_score REAL,
    token_count INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_training_samples_type ON training_samples(document_type);
CREATE INDEX IF NOT EXISTS idx_training_samples_active ON training_samples(is_active, is_test_set);

-- ============================================================
-- MODEL VERSIONS
-- ============================================================
CREATE TABLE IF NOT EXISTS model_versions (
    id TEXT PRIMARY KEY,
    version_name TEXT UNIQUE NOT NULL,
    base_model TEXT NOT NULL DEFAULT 'llama-3.3-70b-versatile',
    backend TEXT NOT NULL DEFAULT 'groq',
    document_type TEXT REFERENCES extraction_schemas(document_type),
    quantization TEXT,
    training_config TEXT,      -- JSON
    training_samples_count INTEGER,
    training_duration_seconds INTEGER,
    evaluation_metrics TEXT,   -- JSON
    model_size_mb INTEGER,
    avg_inference_ms INTEGER,
    avg_cost_per_doc REAL,
    mlflow_run_id TEXT,
    mlflow_model_uri TEXT,
    model_path TEXT,
    status TEXT DEFAULT 'available',
    promoted_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_model_versions_status ON model_versions(status);

-- ============================================================
-- BENCHMARKS
-- ============================================================
CREATE TABLE IF NOT EXISTS benchmarks (
    id TEXT PRIMARY KEY,
    benchmark_name TEXT NOT NULL,
    test_set_size INTEGER NOT NULL,
    results TEXT NOT NULL,   -- JSON
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================
-- Enable WAL mode and foreign keys
-- ============================================================
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
