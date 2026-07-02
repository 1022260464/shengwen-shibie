from __future__ import annotations

import re
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.audio_risk import basic_audio_risk_checks
from app.audio_tools import convert_to_wav_16k_mono

from .config import settings
from .storage import build_storage
from .voiceprint import build_voiceprint, cosine_similarity


app = FastAPI(title=settings.app_name)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

storage = build_storage(settings)
voiceprint_backend = build_voiceprint(settings)

enroll_dir = settings.data_dir / "audio" / "enroll"
verify_dir = settings.data_dir / "audio" / "verify"
topk_dir = settings.data_dir / "audio" / "topk"
for directory in (enroll_dir, verify_dir, topk_dir):
    directory.mkdir(parents=True, exist_ok=True)


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "mode": "voiceprint_only",
        "voiceprint_backend": voiceprint_backend.backend_name,
        "voiceprint_threshold": settings.voiceprint_threshold,
        "duplicate_threshold": settings.voiceprint_duplicate_threshold,
        "reject_duplicate": settings.voiceprint_reject_duplicate,
        "embedding_dim": settings.voiceprint_embedding_dim,
        "storage_backend": settings.storage_backend,
    }


@app.post("/api/enroll")
async def enroll_voiceprint(
    user_id: str = Form(...),
    appid: Optional[str] = Form(None),
    app_id: Optional[str] = Form(None),
    audio: UploadFile = File(...),
) -> dict[str, Any]:
    # 纯声纹入参保留业务标识和音频；不做 ASR、不做 challenge、不关心文本内容。
    enrollment_id = uuid.uuid4().hex
    safe_user = _safe_label(user_id)
    if not safe_user:
        raise HTTPException(status_code=400, detail="user_id_required")
    normalized_appid = _required_business_field(appid or app_id, "appid")

    audio_path = await _save_upload(audio, enroll_dir, f"enroll_{safe_user}")
    reasons = basic_audio_risk_checks(audio_path, settings.max_audio_bytes)
    model_audio_path: Path | None = None
    embedding: list[float] | None = None

    if not reasons:
        try:
            # 保留原有音频规格化逻辑：统一转 16kHz、单声道、WAV。
            model_audio_path = convert_to_wav_16k_mono(audio_path)
            embedding = voiceprint_backend.extract_embedding(model_audio_path)
        except Exception as exc:
            failure_reason = "storage_unavailable" if _is_storage_error(exc) else "voiceprint_extract_failed"
            reasons.append(failure_reason)
            raise HTTPException(status_code=503 if failure_reason == "storage_unavailable" else 400, detail=failure_reason) from exc

    enrolled = not reasons
    if enrolled:
        _try_save_enrollment(
            enrollment_id=enrollment_id,
            user_id=user_id,
            appid=normalized_appid,
            order_id="",
            embedding=embedding,
            enrolled=enrolled,
            voiceprint_backend=voiceprint_backend.backend_name,
            audio_filename=audio_path.name,
            model_audio_filename=model_audio_path.name if model_audio_path else "",
            reasons=reasons,
        )

    return {
        "enrollment_id": enrollment_id,
        "user_id": user_id,
        "appid": normalized_appid,
        "enrolled": enrolled,
        "duplicate_lookup_ms": None,
        "duplicate_threshold": settings.voiceprint_duplicate_threshold,
        "duplicate_candidates": [],
        "duplicate_top_candidates": [],
        "voiceprint_backend": voiceprint_backend.backend_name,
        "audio_filename": audio_path.name,
        "model_audio_filename": model_audio_path.name if model_audio_path else "",
        "reasons": reasons,
    }


@app.post("/api/topk-check")
async def topk_check_voiceprint(
    user_id: str = Form(...),
    appid: Optional[str] = Form(None),
    app_id: Optional[str] = Form(None),
    audio: UploadFile = File(...),
) -> dict[str, Any]:
    check_id = uuid.uuid4().hex
    safe_user = _safe_label(user_id)
    if not safe_user:
        raise HTTPException(status_code=400, detail="user_id_required")
    normalized_appid = _required_business_field(appid or app_id, "appid")

    audio_path = await _save_upload(audio, topk_dir, f"topk_{safe_user}")
    reasons = basic_audio_risk_checks(audio_path, settings.max_audio_bytes)
    model_audio_path: Path | None = None
    duplicate_lookup_ms: float | None = None
    duplicate_candidates: list[dict[str, Any]] = []
    duplicate_top_candidates: list[dict[str, Any]] = []

    if not reasons:
        try:
            model_audio_path = convert_to_wav_16k_mono(audio_path)
            embedding = voiceprint_backend.extract_embedding(model_audio_path)
            duplicate_lookup_started = time.perf_counter()
            raw_candidates = storage.find_similar_templates(
                embedding=embedding,
                exclude_user_id=user_id,
                top_k=settings.voiceprint_duplicate_top_k,
            )
            duplicate_lookup_ms = round((time.perf_counter() - duplicate_lookup_started) * 1000, 3)
            duplicate_top_candidates = [
                _public_duplicate_candidate(candidate)
                for candidate in raw_candidates
            ]
            duplicate_candidates = [
                _public_duplicate_candidate(candidate)
                for candidate in raw_candidates
                if float(candidate["voiceprint_score"]) >= settings.voiceprint_duplicate_threshold
            ]
            print(
                f"voiceprint_template_topk_lookup_ms={duplicate_lookup_ms} "
                f"user_id={user_id} candidates={len(duplicate_candidates)}"
            )
            if duplicate_candidates and settings.voiceprint_reject_duplicate:
                reasons.append("duplicate_voiceprint")
        except Exception as exc:
            failure_reason = "storage_unavailable" if _is_storage_error(exc) else "voiceprint_extract_failed"
            raise HTTPException(status_code=503 if failure_reason == "storage_unavailable" else 400, detail=failure_reason) from exc

    return {
        "check_id": check_id,
        "user_id": user_id,
        "appid": normalized_appid,
        "passed": not reasons,
        "duplicate_lookup_ms": duplicate_lookup_ms,
        "duplicate_threshold": settings.voiceprint_duplicate_threshold,
        "duplicate_candidates": duplicate_candidates,
        "duplicate_top_candidates": duplicate_top_candidates,
        "voiceprint_backend": voiceprint_backend.backend_name,
        "audio_filename": audio_path.name,
        "model_audio_filename": model_audio_path.name if model_audio_path else "",
        "reasons": reasons,
    }


@app.post("/api/verify")
async def verify_voiceprint(
    user_id: str = Form(...),
    appid: Optional[str] = Form(None),
    app_id: Optional[str] = Form(None),
    audio: UploadFile = File(...),
) -> dict[str, Any]:
    # 验证只做 1:1 声纹比对：当前音频 embedding vs user_id 已注册 embedding。
    verification_id = uuid.uuid4().hex
    safe_user = _safe_label(user_id)
    if not safe_user:
        raise HTTPException(status_code=400, detail="user_id_required")
    normalized_appid = _required_business_field(appid or app_id, "appid")

    reasons: list[str] = []
    db_lookup_ms: float | None = None
    voiceprint_score: float | None = None
    voiceprint_match = False
    model_audio_path: Path | None = None

    audio_path = await _save_upload(audio, verify_dir, f"verify_{safe_user}")
    reasons.extend(basic_audio_risk_checks(audio_path, settings.max_audio_bytes))

    try:
        db_lookup_started = time.perf_counter()
        registered = storage.get_voiceprint(user_id)
        db_lookup_ms = round((time.perf_counter() - db_lookup_started) * 1000, 3)
        print(f"voiceprint_db_lookup_ms={db_lookup_ms} user_id={user_id}")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="storage_unavailable") from exc

    if registered is None:
        reasons.append("voiceprint_not_enrolled")

    if not reasons:
        try:
            model_audio_path = convert_to_wav_16k_mono(audio_path)
            current_embedding = voiceprint_backend.extract_embedding(model_audio_path)
            voiceprint_score = cosine_similarity(registered["embedding"], current_embedding)
            voiceprint_match = voiceprint_score >= settings.voiceprint_threshold
            if not voiceprint_match:
                reasons.append("voiceprint_mismatch")
        except Exception:
            reasons.append("voiceprint_extract_failed")

    passed = not reasons and voiceprint_match
    _try_save_verification(
        verification_id=verification_id,
        user_id=user_id,
        appid=normalized_appid,
        order_id="",
        passed=passed,
        voiceprint_match=voiceprint_match,
        voiceprint_score=voiceprint_score,
        voiceprint_threshold=settings.voiceprint_threshold,
        voiceprint_backend=voiceprint_backend.backend_name,
        audio_filename=audio_path.name,
        model_audio_filename=model_audio_path.name if model_audio_path else "",
        reasons=reasons,
    )

    return {
        "verification_id": verification_id,
        "user_id": user_id,
        "appid": normalized_appid,
        "passed": passed,
        "db_lookup_ms": db_lookup_ms,
        "voiceprint_match": voiceprint_match,
        "voiceprint_score": voiceprint_score,
        "voiceprint_threshold": settings.voiceprint_threshold,
        "voiceprint_backend": voiceprint_backend.backend_name,
        "audio_filename": audio_path.name,
        "model_audio_filename": model_audio_path.name if model_audio_path else "",
        "reasons": reasons,
    }


async def _save_upload(upload: UploadFile, directory: Path, stem: str) -> Path:
    suffix = Path(upload.filename or "").suffix.lower() or ".bin"
    target = directory / f"{_safe_label(stem)}_{uuid.uuid4().hex}{suffix}"
    target.write_bytes(await upload.read())
    return target


def _safe_label(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", value.strip()).strip("-_").lower()
    return cleaned[:80]


def _required_business_field(value: Optional[str], field_name: str) -> str:
    normalized = (value or "").strip()
    if not normalized:
        raise HTTPException(status_code=400, detail=f"{field_name}_required")
    return normalized


def _public_duplicate_candidate(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "template_id": str(candidate.get("template_id", "")) if candidate.get("template_id") else None,
        "enrollment_id": str(candidate.get("enrollment_id", "")) if candidate.get("enrollment_id") else None,
        "user_id": candidate.get("user_id"),
        "voiceprint_score": round(float(candidate.get("voiceprint_score", 0.0)), 6),
    }


def _try_save_enrollment(**kwargs: Any) -> None:
    try:
        storage.save_enrollment(**kwargs)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="storage_unavailable") from exc


def _try_save_verification(**kwargs: Any) -> None:
    try:
        storage.save_verification(**kwargs)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="storage_unavailable") from exc


def _is_storage_error(error: Exception) -> bool:
    return error.__class__.__module__.startswith("psycopg")
