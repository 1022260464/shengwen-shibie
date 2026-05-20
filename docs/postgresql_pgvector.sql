-- PostgreSQL + pgvector schema for Vietnam Voiceprint MVP.
--
-- 当前 WeSpeaker english 模型输出 256 维 embedding，因此使用 vector(256)。
-- 如果后续更换声纹模型，必须同步调整 voiceprint_templates.embedding 维度。

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 随机数字挑战。
-- 用于防重放：用户必须朗读本次 challenge 的 digits。
CREATE TABLE IF NOT EXISTS voice_challenges (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT,
    digits SMALLINT[] NOT NULL,
    prompt_vi TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT voice_challenges_digits_not_empty CHECK (cardinality(digits) BETWEEN 3 AND 8),
    CONSTRAINT voice_challenges_digits_range CHECK (
        digits <@ ARRAY[0,1,2,3,4,5,6,7,8,9]::SMALLINT[]
    )
);

CREATE INDEX IF NOT EXISTS idx_voice_challenges_user_created
    ON voice_challenges (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_voice_challenges_expires_at
    ON voice_challenges (expires_at);

-- 用户声纹模板。
-- 当前业务可以只保留每个 user_id 一个 active 模板；如果要支持多次注册历史，保留旧行并将 is_active=false。
CREATE TABLE IF NOT EXISTS voiceprint_templates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    embedding vector(256) NOT NULL,
    model_name TEXT NOT NULL DEFAULT 'wespeaker:english',
    embedding_dim INTEGER NOT NULL DEFAULT 256,
    source_audio_uri TEXT,
    model_audio_uri TEXT,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT voiceprint_templates_embedding_dim_check CHECK (embedding_dim = 256)
);

-- 每个用户只允许一个当前生效模板。
CREATE UNIQUE INDEX IF NOT EXISTS uq_voiceprint_templates_active_user
    ON voiceprint_templates (user_id)
    WHERE is_active;

CREATE INDEX IF NOT EXISTS idx_voiceprint_templates_user_created
    ON voiceprint_templates (user_id, created_at DESC);

-- pgvector 近似检索索引。
-- 当前在线验证通常是按 user_id 取模板后做一次相似度，不一定需要 ANN；
-- 如果后续要做全库声纹碰撞/黑名单搜索，这个索引会有用。
CREATE INDEX IF NOT EXISTS idx_voiceprint_templates_embedding_hnsw
    ON voiceprint_templates
    USING hnsw (embedding vector_cosine_ops);

-- 注册审计记录。
-- 保存每次注册请求的结果，不直接承担在线比对。
CREATE TABLE IF NOT EXISTS voiceprint_enrollments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    template_id UUID REFERENCES voiceprint_templates(id) ON DELETE SET NULL,
    enrolled BOOLEAN NOT NULL,
    voiceprint_backend TEXT NOT NULL,
    source_audio_uri TEXT,
    model_audio_uri TEXT,
    reasons TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_voiceprint_enrollments_user_created
    ON voiceprint_enrollments (user_id, created_at DESC);

-- 验证记录。
-- 无论成功失败都落表，用于审计、排障和阈值调优。
CREATE TABLE IF NOT EXISTS voice_verifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    challenge_id UUID REFERENCES voice_challenges(id) ON DELETE SET NULL,
    template_id UUID REFERENCES voiceprint_templates(id) ON DELETE SET NULL,

    expected_digits SMALLINT[] NOT NULL DEFAULT ARRAY[]::SMALLINT[],
    spoken_digits SMALLINT[] NOT NULL DEFAULT ARRAY[]::SMALLINT[],
    asr_text TEXT NOT NULL DEFAULT '',
    content_match BOOLEAN NOT NULL DEFAULT false,

    voiceprint_match BOOLEAN NOT NULL DEFAULT false,
    voiceprint_score DOUBLE PRECISION,
    voiceprint_threshold DOUBLE PRECISION NOT NULL,

    passed BOOLEAN NOT NULL DEFAULT false,
    reasons TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],

    asr_backend TEXT NOT NULL,
    voiceprint_backend TEXT NOT NULL,
    source_audio_uri TEXT,
    model_audio_uri TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_voice_verifications_user_created
    ON voice_verifications (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_voice_verifications_challenge
    ON voice_verifications (challenge_id);

CREATE INDEX IF NOT EXISTS idx_voice_verifications_passed_created
    ON voice_verifications (passed, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_voice_verifications_reasons_gin
    ON voice_verifications USING gin (reasons);

-- 常用查询示例：
--
-- 1. 取用户当前生效声纹模板
-- SELECT id, embedding
-- FROM voiceprint_templates
-- WHERE user_id = $1 AND is_active = true;
--
-- 2. 计算当前 embedding 与注册模板的 cosine distance / similarity
-- -- pgvector 的 <=> 是 cosine distance，越小越像；相似度可用 1 - distance。
-- SELECT
--     id,
--     1 - (embedding <=> $1::vector) AS cosine_similarity
-- FROM voiceprint_templates
-- WHERE user_id = $2 AND is_active = true;
--
-- 3. 全库查找最相似声纹，用于黑名单或重复注册排查
-- SELECT
--     user_id,
--     id AS template_id,
--     1 - (embedding <=> $1::vector) AS cosine_similarity
-- FROM voiceprint_templates
-- WHERE is_active = true
-- ORDER BY embedding <=> $1::vector
-- LIMIT 10;
