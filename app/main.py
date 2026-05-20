from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .asr import build_asr
from .audio_risk import basic_audio_risk_checks
from .audio_tools import convert_to_wav_16k_mono
from .challenge import (
    digits_to_prompt,
    digits_to_tts_text,
    extract_digit_sequence,
    generate_digits,
)
from .config import settings
from .storage import Storage
from .tts import build_tts
from .voiceprint import build_voiceprint, cosine_similarity


class ChallengeRequest(BaseModel):
    # 前端可传 length 改变本次挑战数字长度；全局默认值在 .env 的 CHALLENGE_LENGTH。
    length: int | None = Field(default=None, ge=3, le=8)


class TTSRequest(BaseModel):
    # challenge_id 用于按本次随机数字生成测试语音；text 用于手动合成任意测试文本。
    challenge_id: str | None = None
    text: str | None = None
    label: str | None = None


# 这里是后端进程启动时的全局初始化区。
# 如果要替换数据库、ASR、声纹或 TTS 后端，优先改 .env，再看对应 build_* 模块。
app = FastAPI(title=settings.app_name)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

storage = Storage(settings.sqlite_path)
asr_backend = build_asr(settings)
voiceprint_backend = build_voiceprint(settings)
tts_backend = build_tts(settings)

# 音频落盘目录。业务上如果要改成 OSS/S3/MinIO，不要在接口里散改，
# 可以先从这里和 _save_upload() 收口替换。
tts_dir = settings.data_dir / "tts"
enroll_dir = settings.data_dir / "audio" / "enroll"
verify_dir = settings.data_dir / "audio" / "verify"
for directory in (tts_dir, enroll_dir, verify_dir):
    directory.mkdir(parents=True, exist_ok=True)

frontend_dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
frontend_index = frontend_dist / "index.html"
frontend_assets = frontend_dist / "assets"
legacy_index = Path(__file__).resolve().parents[1] / "web" / "index.html"

app.mount("/media/tts", StaticFiles(directory=str(tts_dir)), name="tts-media")
if frontend_assets.exists():
    app.mount("/assets", StaticFiles(directory=str(frontend_assets)), name="assets")


@app.get("/")
def frontend() -> FileResponse:
    # 生产/演示模式优先返回 Vue 构建产物；没有构建时回退到旧静态 HTML。
    if frontend_index.exists():
        return FileResponse(frontend_index)
    if legacy_index.exists():
        return FileResponse(legacy_index)
    raise HTTPException(status_code=404, detail="frontend_not_built")


@app.get("/health")
def health() -> dict[str, str]:
    # 前端启动页建议先调这个接口，确认是否真的是 whisper/wespeaker，而不是 mock。
    return {
        "status": "ok",
        "asr_backend": asr_backend.backend_name,
        "voiceprint_backend": voiceprint_backend.backend_name,
        "tts_backend": tts_backend.backend_name,
    }


@app.post("/api/challenges")
def create_challenge(payload: ChallengeRequest) -> dict[str, Any]:
    # 业务目的：生成一次性随机数字挑战，防止用户拿旧录音或固定录音反复验证。
    # 数字生成规则在 app/challenge.py；有效期在 .env 的 CHALLENGE_TTL_SECONDS。
    length = payload.length or settings.challenge_length
    digits = generate_digits(length)
    prompt = digits_to_prompt(digits)
    challenge_id = uuid.uuid4().hex
    expires_at = datetime.now(timezone.utc).timestamp() + settings.challenge_ttl_seconds
    expires_at_dt = datetime.fromtimestamp(expires_at, timezone.utc)

    storage.create_challenge(
        challenge_id=challenge_id,
        digits=digits,
        prompt=prompt,
        expires_at=expires_at_dt,
    )

    return {
        "challenge_id": challenge_id,
        "digits": digits,
        "prompt_vi": prompt,
        "expires_at": expires_at_dt.isoformat(),
    }


@app.post("/api/tts")
async def synthesize_tts(payload: TTSRequest) -> dict[str, str]:
    # 只用于开发联调：把越南语数字合成为测试音频。
    # 生产身份核验不要把这个接口暴露给真实用户当作活体依据。
    text = (payload.text or "").strip()
    label = payload.label or "manual"

    if payload.challenge_id:
        # 按 challenge 生成时，后端重新从数据库取数字，避免前端篡改 text。
        challenge = storage.get_challenge(payload.challenge_id)
        if challenge is None:
            raise HTTPException(status_code=404, detail="challenge_not_found")
        digits = _decode_digits(challenge["digits_json"])
        text = digits_to_tts_text(digits)
        label = payload.label or f"challenge-{payload.challenge_id[:8]}"

    if not text:
        raise HTTPException(status_code=400, detail="text_or_challenge_id_required")

    safe_label = _safe_label(label)
    # 文件名包含业务标签和 UUID，便于排查但避免重名覆盖。
    filename = f"tts_{safe_label}_{uuid.uuid4().hex}.mp3"
    output_path = tts_dir / filename
    await tts_backend.synthesize(text, output_path)

    return {
        "text": text,
        "label": safe_label,
        "filename": filename,
        "audio_url": f"/media/tts/{filename}",
        "audio_path": str(output_path),
        "tts_backend": tts_backend.backend_name,
        "voice": getattr(tts_backend, "voice", ""),
    }


@app.post("/api/enroll")
async def enroll_voiceprint(
    user_id: str = Form(...),
    audio: UploadFile = File(...),
) -> dict[str, Any]:
    # 注册阶段：保存原始音频 -> 转模型 WAV -> 提取声纹 embedding -> 写入 voiceprints 表。
    # 如果要改注册策略，比如多段音频取均值、要求最小时长，可以从这里扩展。
    safe_user = _safe_label(user_id)
    if not safe_user:
        raise HTTPException(status_code=400, detail="user_id_required")

    audio_path = await _save_upload(audio, enroll_dir, f"enroll_{safe_user}")
    # 当前 MVP 只检查空文件和大小；真正的活体/反重放/反合成检测应接入 app/audio_risk.py。
    reasons = basic_audio_risk_checks(audio_path, settings.max_audio_bytes)
    if reasons:
        return {
            "user_id": user_id,
            "enrolled": False,
            "voiceprint_backend": voiceprint_backend.backend_name,
            "audio_filename": audio_path.name,
            "reasons": reasons,
        }

    try:
        # 所有模型统一吃 16kHz 单声道 WAV，避免浏览器 webm/mp3/m4a 兼容性问题。
        model_audio_path = convert_to_wav_16k_mono(audio_path)
        embedding = voiceprint_backend.extract_embedding(model_audio_path)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="audio_decode_failed") from exc

    storage.save_voiceprint(user_id, embedding)
    return {
        "user_id": user_id,
        "enrolled": True,
        "voiceprint_backend": voiceprint_backend.backend_name,
        "audio_filename": audio_path.name,
        "model_audio_filename": model_audio_path.name,
    }


@app.post("/api/verify")
async def verify_challenge(
    user_id: str = Form(...),
    challenge_id: str = Form(...),
    audio: UploadFile = File(...),
) -> dict[str, Any]:
    # 验证阶段的核心判定：
    # 1. challenge 有效且未使用
    # 2. Whisper 识别出的数字等于 challenge 数字
    # 3. 当前声纹与注册声纹相似度达到 VOICEPRINT_THRESHOLD
    verification_id = uuid.uuid4().hex
    reasons: list[str] = []
    asr_text = ""
    spoken_digits: list[int] = []
    expected_digits: list[int] = []
    content_match = False
    voiceprint_match = False
    voiceprint_score: float | None = None
    model_audio_path: Path | None = None

    challenge = storage.get_challenge(challenge_id)
    if challenge is None:
        reasons.append("challenge_not_found")
    else:
        # challenge 的数字存在 SQLite 里，验证时以后端存储为准，不信任前端传回的数字。
        expected_digits = _decode_digits(challenge["digits_json"])
        expires_at = _parse_datetime(challenge["expires_at"])
        if datetime.now(timezone.utc) > expires_at:
            reasons.append("challenge_expired")
        if int(challenge["used"]):
            reasons.append("challenge_already_used")

    safe_user = _safe_label(user_id)
    safe_challenge = _safe_label(challenge_id[:12])
    audio_path = await _save_upload(audio, verify_dir, f"verify_{safe_user}_{safe_challenge}")
    reasons.extend(basic_audio_risk_checks(audio_path, settings.max_audio_bytes))

    if "empty_audio" not in reasons and "audio_too_large" not in reasons:
        try:
            model_audio_path = convert_to_wav_16k_mono(audio_path)
            # 内容校验：ASR 只负责把音频转文本；越南语数字解析在 app/challenge.py。
            asr_text = asr_backend.transcribe(model_audio_path)
            spoken_digits = extract_digit_sequence(asr_text)
            content_match = bool(expected_digits) and spoken_digits == expected_digits
            if expected_digits and not content_match:
                reasons.append("asr_digits_mismatch")
        except Exception:
            reasons.append("audio_decode_failed")

    registered_embedding = storage.get_voiceprint(user_id)
    if registered_embedding is None:
        reasons.append("voiceprint_not_enrolled")
    elif model_audio_path is not None and model_audio_path.exists():
        try:
            # 声纹校验：WeSpeaker 提取当前音频 embedding，再与注册 embedding 算余弦相似度。
            current_embedding = voiceprint_backend.extract_embedding(model_audio_path)
            voiceprint_score = cosine_similarity(registered_embedding, current_embedding)
            voiceprint_match = voiceprint_score >= settings.voiceprint_threshold
            if not voiceprint_match:
                reasons.append("voiceprint_mismatch")
        except Exception:
            reasons.append("voiceprint_extract_failed")

    passed = not reasons and content_match and voiceprint_match
    if passed:
        # 验证成功后立刻标记 challenge 已使用，避免同一段通过录音被重复提交。
        storage.mark_challenge_used(challenge_id)

    # 成功和失败都落验证记录，便于后续排查、审计和阈值调优。
    storage.save_verification(
        verification_id=verification_id,
        user_id=user_id,
        challenge_id=challenge_id,
        asr_text=asr_text,
        spoken_digits=spoken_digits,
        passed=passed,
        voiceprint_score=voiceprint_score,
        reasons=reasons,
    )

    return {
        "verification_id": verification_id,
        "passed": passed,
        "expected_digits": expected_digits,
        "spoken_digits": spoken_digits,
        "asr_text": asr_text,
        "content_match": content_match,
        "voiceprint_match": voiceprint_match,
        "voiceprint_score": voiceprint_score,
        "voiceprint_threshold": settings.voiceprint_threshold,
        "asr_backend": asr_backend.backend_name,
        "voiceprint_backend": voiceprint_backend.backend_name,
        "audio_filename": audio_path.name,
        "model_audio_filename": model_audio_path.name if model_audio_path else "",
        "reasons": reasons,
    }


async def _save_upload(upload: UploadFile, directory: Path, stem: str) -> Path:
    # 所有上传文件统一从这里落盘；未来替换对象存储时优先改这个函数。
    suffix = Path(upload.filename or "").suffix.lower() or ".bin"
    safe_stem = _safe_label(stem)
    target = directory / f"{safe_stem}_{uuid.uuid4().hex}{suffix}"
    target.write_bytes(await upload.read())
    return target


def _safe_label(value: str) -> str:
    # 文件名安全清洗：保留字母、数字、下划线、短横线，避免路径穿越和奇怪字符。
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", value.strip()).strip("-_").lower()
    return cleaned[:80]


def _decode_digits(value: str) -> list[int]:
    return [int(item) for item in json.loads(value)]


def _parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)
