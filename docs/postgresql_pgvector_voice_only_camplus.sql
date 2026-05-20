-- PostgreSQL + pgvector schema for voice-only CAM++ ONNX backend.
--
-- CAM++ ONNX 研究模型输出 192 维 speaker embedding，因此这里使用 vector(192)。
-- 如果后续换回 WeSpeaker english，需要改为 vector(256)。

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE SCHEMA IF NOT EXISTS voiceprint;

-- 当前生效声纹模板。
-- 业务模式：每个 user_id 保留一个 active 模板；重复注册会生成新模板并停用旧模板。
CREATE TABLE IF NOT EXISTS voiceprint.voiceprint_templates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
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

-- 1:1 验证按 user_id 查询模板时不依赖 ANN 索引。
-- 如果后续需要做黑名单、重复注册、全库相似声纹检索，再启用 HNSW 索引。
CREATE INDEX IF NOT EXISTS idx_voiceprint_templates_embedding_hnsw
    ON voiceprint.voiceprint_templates
    USING hnsw (embedding vector_cosine_ops);

-- 注册审计。
CREATE TABLE IF NOT EXISTS voiceprint.voiceprint_enrollments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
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

-- 验证审计。
CREATE TABLE IF NOT EXISTS voiceprint.voiceprint_verifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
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

-- 查询当前用户声纹相似度。
-- pgvector 的 <=> 是 cosine distance；1 - distance 即 cosine similarity。
--
-- SELECT
--     id AS template_id,
--     1 - (embedding <=> $1::vector) AS voiceprint_score
-- FROM voiceprint_templates
-- WHERE user_id = $2 AND is_active = true;

-- 执行后自检：DBeaver 结果集中应能看到 3 张表。
SELECT table_schema, table_name
FROM information_schema.tables
WHERE table_schema = 'voiceprint'
  AND table_name IN (
      'voiceprint_templates',
      'voiceprint_enrollments',
      'voiceprint_verifications'
  )
ORDER BY table_name;
