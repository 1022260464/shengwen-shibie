-- PostgreSQL + pgvector schema for voice-only CAM++ ONNX backend.
--
-- CAM++ ONNX model outputs 192-dimensional speaker embeddings, so this schema
-- uses vector(192).

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE SCHEMA IF NOT EXISTS voiceprint;

-- Current active voiceprint templates.
-- Business rule: each user_id has one active template. Re-enrollment creates a
-- new template and disables the old active template.
CREATE TABLE IF NOT EXISTS voiceprint.voiceprint_templates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    appid TEXT NOT NULL DEFAULT '',
    order_id TEXT NOT NULL DEFAULT '',
    embedding vector(192) NOT NULL,
    model_name TEXT NOT NULL DEFAULT 'campplus_onnx',
    embedding_dim INTEGER NOT NULL DEFAULT 192,
    source_audio_uri TEXT,
    model_audio_uri TEXT,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT voiceprint_templates_embedding_dim_check CHECK (embedding_dim = 192)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_voiceprint_templates_active_user
    ON voiceprint.voiceprint_templates (user_id)
    WHERE is_active;

CREATE INDEX IF NOT EXISTS idx_voiceprint_templates_user_created
    ON voiceprint.voiceprint_templates (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_voiceprint_templates_embedding_hnsw
    ON voiceprint.voiceprint_templates
    USING hnsw (embedding vector_cosine_ops);

-- Enrollment audit records.
-- Demo logic stores the enrollment embedding here as historical enrollment data.
CREATE TABLE IF NOT EXISTS voiceprint.voiceprint_enrollments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    appid TEXT NOT NULL DEFAULT '',
    order_id TEXT NOT NULL DEFAULT '',
    embedding vector(192),
    template_id UUID REFERENCES voiceprint.voiceprint_templates(id) ON DELETE SET NULL,
    enrolled BOOLEAN NOT NULL,
    voiceprint_backend TEXT NOT NULL DEFAULT 'campplus_onnx',
    source_audio_uri TEXT,
    model_audio_uri TEXT,
    reasons TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_voiceprint_enrollments_user_created
    ON voiceprint.voiceprint_enrollments (user_id, created_at DESC);

-- Verification audit records.
CREATE TABLE IF NOT EXISTS voiceprint.voiceprint_verifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    appid TEXT NOT NULL DEFAULT '',
    order_id TEXT NOT NULL DEFAULT '',
    template_id UUID REFERENCES voiceprint.voiceprint_templates(id) ON DELETE SET NULL,
    passed BOOLEAN NOT NULL DEFAULT false,
    voiceprint_match BOOLEAN NOT NULL DEFAULT false,
    voiceprint_score DOUBLE PRECISION,
    voiceprint_threshold DOUBLE PRECISION NOT NULL,
    voiceprint_backend TEXT NOT NULL DEFAULT 'campplus_onnx',
    source_audio_uri TEXT,
    model_audio_uri TEXT,
    reasons TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_voiceprint_verifications_user_created
    ON voiceprint.voiceprint_verifications (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_voiceprint_verifications_passed_created
    ON voiceprint.voiceprint_verifications (passed, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_voiceprint_verifications_reasons_gin
    ON voiceprint.voiceprint_verifications USING gin (reasons);

-- Migration for existing databases created from older schema versions.
ALTER TABLE voiceprint.voiceprint_templates
    ADD COLUMN IF NOT EXISTS appid TEXT NOT NULL DEFAULT '';

ALTER TABLE voiceprint.voiceprint_templates
    ADD COLUMN IF NOT EXISTS order_id TEXT NOT NULL DEFAULT '';

ALTER TABLE voiceprint.voiceprint_enrollments
    ADD COLUMN IF NOT EXISTS appid TEXT NOT NULL DEFAULT '';

ALTER TABLE voiceprint.voiceprint_enrollments
    ADD COLUMN IF NOT EXISTS order_id TEXT NOT NULL DEFAULT '';

ALTER TABLE voiceprint.voiceprint_enrollments
    ADD COLUMN IF NOT EXISTS embedding vector(192);

ALTER TABLE voiceprint.voiceprint_enrollments
    ALTER COLUMN embedding TYPE vector(192)
    USING embedding::vector(192);

ALTER TABLE voiceprint.voiceprint_verifications
    ADD COLUMN IF NOT EXISTS appid TEXT NOT NULL DEFAULT '';

ALTER TABLE voiceprint.voiceprint_verifications
    ADD COLUMN IF NOT EXISTS order_id TEXT NOT NULL DEFAULT '';

-- Recreate the enrollment embedding index after the column has fixed dimensions.
CREATE INDEX IF NOT EXISTS idx_voiceprint_enrollments_embedding_hnsw
    ON voiceprint.voiceprint_enrollments
    USING hnsw (embedding vector_cosine_ops)
    WHERE embedding IS NOT NULL;

-- Query current user voiceprint similarity.
-- pgvector <=> is cosine distance; 1 - distance is cosine similarity.
--
-- SELECT
--     id AS template_id,
--     1 - (embedding <=> $1::vector) AS voiceprint_score
-- FROM voiceprint.voiceprint_templates
-- WHERE user_id = $2 AND is_active = true;

-- Self-check: DBeaver should show these three tables.
SELECT table_schema, table_name
FROM information_schema.tables
WHERE table_schema = 'voiceprint'
  AND table_name IN (
      'voiceprint_templates',
      'voiceprint_enrollments',
      'voiceprint_verifications'
  )
ORDER BY table_name;
