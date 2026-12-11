from typing import Literal

from pathlib import Path
from datetime import datetime, timedelta
import logging
import shutil
import subprocess
import json
import tempfile
from uuid import uuid4
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request

from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import text
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, HttpUrl
from urllib.parse import quote

from .ai import generate_script, generate_ideas, generate_storyboard, generate_publishing_pack
from .config import settings, validate_runtime_settings
from .database import initialize_database, database_connection, core_database_connection, set_database_tenant, reset_database_tenant, verify_postgres_runtime_role
from .auth import get_current_user
from .video_factory import render_video_file
from .tts import synthesize_voice
from .whisper_service import whisper_status, transcribe_file
from .storage import get_media_storage, sha256_stream, tenant_object_key, validate_media_signature
from .rate_limits import enforce_usage_limit
from .style_engine import router as style_router
from .style_recommender import router as style_recommendation_router
from .production_qa import router as production_qa_router

logger = logging.getLogger("uceng.api")
app = FastAPI(title=settings.app_name, version="0.5.0")
app.include_router(style_router)
app.include_router(style_recommendation_router)
app.include_router(production_qa_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["*"],
)


# Public endpoints are deliberately limited to health and immutable style catalogs.
# Every workspace, AI, media, rendering, publishing, diagnostics, and production API
# requires a verified Supabase account and runs against that account's isolated DB.
EXPENSIVE_API_LIMITS = {
    "/api/ai/script": ("ai", "ai_requests_per_minute", "ai_requests_per_day"),
    "/api/ai/ideas": ("ai", "ai_requests_per_minute", "ai_requests_per_day"),
    "/api/ai/storyboard": ("ai", "ai_requests_per_minute", "ai_requests_per_day"),
    "/api/ai/publishing-pack": ("ai", "ai_requests_per_minute", "ai_requests_per_day"),
    "/api/whisper/transcribe": ("whisper", "whisper_requests_per_minute", "whisper_requests_per_day"),
    "/api/video/render": ("render", "render_requests_per_minute", "render_requests_per_day"),
    "/api/tts/generate": ("tts", "tts_requests_per_minute", "tts_requests_per_day"),
}


PUBLIC_API_PATHS = {
    "/api/health",
    "/api/styles/catalog",
    "/api/styles/visual-profiles",
    "/api/styles/presets",
    "/api/styles/recommend",
}


@app.middleware("http")
async def enforce_account_and_workspace_isolation(request: Request, call_next):
    if not request.url.path.startswith("/api/") or request.method == "OPTIONS":
        return await call_next(request)
    if request.url.path in PUBLIC_API_PATHS:
        return await call_next(request)

    try:
        user = await run_in_threadpool(
            get_current_user, request.headers.get("authorization")
        )
    except HTTPException as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=exc.headers,
        )
    tenant_token = set_database_tenant(user.id)
    try:
        # Create this account's schema on first authenticated use. The owner's
        # pre-existing local database is never implicitly exposed to new accounts.
        await run_in_threadpool(initialize_database)
        request.state.user = user
        try:
            await run_in_threadpool(reconcile_stale_uploads)
        except Exception:
            logger.exception("Stale media reconciliation failed for tenant %s", user.id)
        policy = EXPENSIVE_API_LIMITS.get(request.url.path)
        if policy is not None:
            bucket_key, minute_setting, day_setting = policy
            allowed, retry_after = await run_in_threadpool(
                enforce_usage_limit,
                user.id,
                bucket_key,
                getattr(settings, minute_setting),
                getattr(settings, day_setting),
            )
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Batas penggunaan sementara tercapai. Coba lagi setelah jeda yang ditentukan.",
                        "code": "usage_limit_exceeded",
                    },
                    headers={"Retry-After": str(retry_after)},
                )
        return await call_next(request)
    finally:
        reset_database_tenant(tenant_token)


class ScriptRequest(BaseModel):
    topic: str = Field(min_length=5, max_length=300)
    content_format: Literal["youtube_short", "facebook_reel", "youtube_long"] = "youtube_short"
    duration_seconds: int = Field(default=60, ge=15, le=1800)
    tone: str = Field(default="informatif, santai, dan mudah dipahami", min_length=3, max_length=120)


class SaveScriptRequest(BaseModel):
    topic: str = Field(min_length=5, max_length=300)
    content_format: Literal["youtube_short", "facebook_reel", "youtube_long"]
    duration_seconds: int = Field(ge=15, le=1800)
    tone: str = Field(min_length=3, max_length=120)
    script: str = Field(min_length=1, max_length=50000)


@app.on_event("startup")
def startup():
    validate_runtime_settings()
    initialize_database()
    if settings.app_env.strip().lower() == "production":
        verify_postgres_runtime_role()


@app.get("/api/health")
def health():
    initialize_database()
    with core_database_connection() as conn:
        conn.execute(text("SELECT 1")).scalar_one()
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": "0.5.0",
        "database": "ok",
        "ai_configured": bool(settings.gemini_api_key),
    }


@app.get("/api/whisper/status")
def get_whisper_status():
    return whisper_status()


@app.post("/api/whisper/transcribe")
async def transcribe_media(file: UploadFile = File(...), language: str = "auto", backend: str = "auto"):
    suffix = Path(file.filename or "media.wav").suffix.lower()
    if suffix not in {".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac", ".mp4", ".mov", ".mkv", ".webm"}:
        raise HTTPException(status_code=415, detail="Format audio/video tidak didukung.")
    upload_stream = file.file
    upload_stream.seek(0, 2)
    size_bytes = upload_stream.tell()
    upload_stream.seek(0)
    if size_bytes <= 0:
        raise HTTPException(status_code=400, detail="File kosong.")
    if size_bytes > 100 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Ukuran file maksimal 100 MB.")
    header = await file.read(16)
    await file.seek(0)
    if not validate_media_signature(file.filename or "media.wav", header):
        raise HTTPException(status_code=415, detail="Isi file tidak sesuai dengan format audio/video.")
    try:
        with tempfile.NamedTemporaryFile(prefix="uceng-whisper-", suffix=suffix) as temp:
            await run_in_threadpool(shutil.copyfileobj, upload_stream, temp, 1024 * 1024)
            temp.flush()
            result = await run_in_threadpool(
                transcribe_file, Path(temp.name), language=language, backend=backend
            )
        return result
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/dashboard")
def dashboard():
    with core_database_connection() as conn:
        count = conn.execute(text("SELECT COUNT(*) AS total FROM projects")).scalar_one()
        scripts = conn.execute(text("SELECT COUNT(*) AS total FROM generated_scripts")).scalar_one()
        ideas = conn.execute(text("SELECT COUNT(*) AS total FROM trend_ideas")).scalar_one()
        videos = conn.execute(text("SELECT COUNT(*) AS total FROM media_assets WHERE media_type = 'video'")).scalar_one()
        planned = conn.execute(text("SELECT COUNT(*) AS total FROM publishing_items")).scalar_one()
        completed_renders = conn.execute(text("SELECT COUNT(*) AS total FROM render_jobs WHERE status = 'completed'")).scalar_one()
    return {
        "projects": count,
        "saved_scripts": scripts,
        "trend_ideas": ideas,
        "video_assets": videos,
        "completed_renders": completed_renders,
        "publishing_items": planned,
        "pipeline": "active",
        "ai_configured": bool(settings.gemini_api_key),
    }


@app.post("/api/ai/script")
def create_script(payload: ScriptRequest):
    if not settings.gemini_api_key:
        raise HTTPException(status_code=503, detail="Gemini belum dikonfigurasi di server.")
    try:
        script = generate_script(
            topic=payload.topic,
            content_format=payload.content_format,
            duration_seconds=payload.duration_seconds,
            tone=payload.tone,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"script": script, "model": settings.gemini_model}


@app.post("/api/scripts", status_code=201)
def save_script(payload: SaveScriptRequest):
    title = payload.topic.strip()[:120]
    with core_database_connection() as conn:
        row = conn.execute(text("""INSERT INTO generated_scripts
            (title, topic, content_format, duration_seconds, tone, script_text)
            VALUES (:title, :topic, :content_format, :duration_seconds, :tone, :script_text)
            RETURNING id, title, topic, content_format, duration_seconds, tone, script_text, created_at"""),
            {"title": title, "topic": payload.topic.strip(), "content_format": payload.content_format,
             "duration_seconds": payload.duration_seconds, "tone": payload.tone.strip(),
             "script_text": payload.script.strip()}).mappings().one()
    return dict(row)


@app.get("/api/scripts")
def list_scripts():
    with core_database_connection() as conn:
        rows = conn.execute(text("SELECT id, title, topic, content_format, duration_seconds, tone, script_text, created_at FROM generated_scripts ORDER BY id DESC LIMIT 100")).mappings().all()
    return {"items": [dict(row) for row in rows]}


class TrendIdeaRequest(BaseModel):
    niche: str = Field(min_length=3, max_length=160)
    audience: str = Field(default="pengguna teknologi Indonesia", min_length=3, max_length=160)
    count: int = Field(default=6, ge=3, le=10)


@app.post("/api/ai/ideas")
def create_ideas(payload: TrendIdeaRequest):
    if not settings.gemini_api_key:
        raise HTTPException(status_code=503, detail="Gemini belum dikonfigurasi di server.")
    try:
        ideas = generate_ideas(payload.niche, payload.audience, payload.count)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    saved = []
    with core_database_connection() as conn:
        for idea in ideas:
            row = conn.execute(text("""INSERT INTO trend_ideas
                (title, angle, audience, content_format, hook, validation_note, niche, source_type)
                VALUES (:title, :angle, :audience, :content_format, :hook, :validation_note, :niche, 'ai_idea')
                RETURNING *"""),
                {"title": idea["title"], "angle": idea["angle"], "audience": idea["audience"],
                 "content_format": idea["format"], "hook": idea["hook"],
                 "validation_note": idea["validation_note"], "niche": payload.niche.strip()}).mappings().one()
            saved.append(dict(row))
    return {"items": saved, "kind": "ai_ideas_not_live_trends", "model": settings.gemini_model}


@app.get("/api/ideas")
def list_ideas():
    with core_database_connection() as conn:
        rows = conn.execute(text("SELECT * FROM trend_ideas ORDER BY id DESC LIMIT 100")).mappings().all()
    return {"items": [dict(row) for row in rows]}


class ResearchSourceRequest(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    source_url: HttpUrl
    notes: str = Field(default="", max_length=3000)


@app.post("/api/research/sources", status_code=201)
def add_research_source(payload: ResearchSourceRequest):
    with core_database_connection() as conn:
        row = conn.execute(text("INSERT INTO research_sources (title, source_url, notes) VALUES (:title, :source_url, :notes) RETURNING *"),
            {"title": payload.title.strip(), "source_url": str(payload.source_url), "notes": payload.notes.strip()}).mappings().one()
    return dict(row)


@app.get("/api/research/sources")
def list_research_sources():
    with core_database_connection() as conn:
        rows = conn.execute(text("SELECT * FROM research_sources ORDER BY id DESC LIMIT 200")).mappings().all()
    return {"items": [dict(row) for row in rows]}



class StoryboardRequest(BaseModel):
    script_id: int | None = Field(default=None, ge=1)
    title: str = Field(min_length=3, max_length=180)
    script_text: str = Field(min_length=20, max_length=50000)
    scene_count: int = Field(default=6, ge=3, le=12)


@app.post("/api/ai/storyboard", status_code=201)
def create_storyboard(payload: StoryboardRequest):
    if not settings.gemini_api_key:
        raise HTTPException(status_code=503, detail="Gemini belum dikonfigurasi di server.")
    try:
        scenes = generate_storyboard(payload.script_text, payload.scene_count)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    import json
    with core_database_connection() as conn:
        row = conn.execute(text("INSERT INTO storyboards (script_id, title, storyboard_json) VALUES (:script_id, :title, :storyboard_json) RETURNING *"),
            {"script_id": payload.script_id, "title": payload.title.strip(),
             "storyboard_json": json.dumps(scenes, ensure_ascii=False)}).mappings().one()
    result = dict(row)
    result["scenes"] = scenes
    return result


@app.get("/api/storyboards")
def list_storyboards():
    import json
    with core_database_connection() as conn:
        rows = conn.execute(text("SELECT * FROM storyboards ORDER BY id DESC LIMIT 100")).mappings().all()
    items = []
    for row in rows:
        item = dict(row)
        item["scenes"] = json.loads(item.pop("storyboard_json"))
        items.append(item)
    return {"items": items}



MEDIA_ROOT = Path(__file__).resolve().parents[1] / "data" / "media"
MAX_MEDIA_BYTES = 100 * 1024 * 1024
ALLOWED_MEDIA_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp", ".gif",
    ".mp4", ".mov", ".m4v", ".webm",
    ".mp3", ".wav", ".m4a", ".ogg", ".aac",
}


def _reserve_media_asset(owner_id: str, original_name: str, stored_name: str,
                         media_type: str, mime_type: str, size_bytes: int,
                         sha256: str | None = None) -> int:
    with core_database_connection() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:owner_id, 0))"),
                {"owner_id": owner_id},
            )
        used_bytes = conn.execute(
            text("SELECT COALESCE(SUM(size_bytes), 0) FROM media_assets")
        ).scalar_one()
        if used_bytes + size_bytes > settings.media_storage_quota_bytes:
            raise HTTPException(status_code=413, detail="Kuota penyimpanan akun sudah penuh.")
        return conn.execute(
            text("""INSERT INTO media_assets
            (original_name, stored_name, media_type, mime_type, size_bytes, upload_status, sha256)
            VALUES (:original_name, :stored_name, :media_type, :mime_type, :size_bytes, 'uploading', :sha256)
            RETURNING id"""),
            {"original_name": original_name, "stored_name": stored_name,
             "media_type": media_type, "mime_type": mime_type, "size_bytes": size_bytes,
             "sha256": sha256},
        ).scalar_one()


def _mark_media_ready(media_id: int):
    with core_database_connection() as conn:
        row = conn.execute(
            text("UPDATE media_assets SET upload_status = 'ready' WHERE id = :media_id RETURNING *"),
            {"media_id": media_id},
        ).mappings().one()
    return dict(row)


def _delete_media_record(media_id: int):
    with core_database_connection() as conn:
        conn.execute(text("DELETE FROM media_assets WHERE id = :media_id"), {"media_id": media_id})


def reconcile_stale_uploads() -> int:
    """Remove abandoned upload reservations and their private objects for the active tenant."""
    cutoff = (datetime.utcnow() - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
    with core_database_connection() as conn:
        stale_rows = conn.execute(
            text("""SELECT id, stored_name FROM media_assets
            WHERE upload_status = 'uploading' AND created_at < :cutoff
            ORDER BY id LIMIT 100"""),
            {"cutoff": cutoff},
        ).mappings().all()
    if not stale_rows:
        return 0

    storage = get_media_storage(MEDIA_ROOT)
    removed = 0
    for row in stale_rows:
        try:
            storage.delete(row["stored_name"])
        except Exception:
            logger.exception("Could not remove stale media object %s", row["id"])
            continue
        with core_database_connection() as conn:
            result = conn.execute(
                text("""DELETE FROM media_assets
                WHERE id = :media_id AND upload_status = 'uploading'
                  AND created_at < :cutoff"""),
                {"media_id": row["id"], "cutoff": cutoff},
            )
            removed += result.rowcount
    return removed


@app.post("/api/media", status_code=201)
async def upload_media(request: Request, file: UploadFile = File(...)):
    original_name = Path(file.filename or "upload").name[:240]
    suffix = Path(original_name).suffix.lower()
    if suffix not in ALLOWED_MEDIA_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Format media belum didukung.")
    media_type = "image" if suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif"} else (
        "video" if suffix in {".mp4", ".mov", ".m4v", ".webm"} else "audio"
    )
    upload_stream = file.file
    upload_stream.seek(0, 2)
    size_bytes = upload_stream.tell()
    upload_stream.seek(0)
    if size_bytes <= 0:
        raise HTTPException(status_code=400, detail="File kosong.")
    if size_bytes > MAX_MEDIA_BYTES:
        raise HTTPException(status_code=413, detail="Ukuran file maksimal 100 MB.")
    header = await file.read(16)
    await file.seek(0)
    if not validate_media_signature(original_name, header):
        raise HTTPException(status_code=415, detail="Isi file tidak sesuai dengan format media yang dipilih.")
    storage = get_media_storage(MEDIA_ROOT)
    stored_name = tenant_object_key(request.state.user.id, str(uuid4()), suffix)
    mime_type = file.content_type or "application/octet-stream"
    sha256 = await run_in_threadpool(sha256_stream, upload_stream)
    media_id = _reserve_media_asset(
        request.state.user.id, original_name, stored_name, media_type, mime_type, size_bytes, sha256
    )
    try:
        await run_in_threadpool(storage.put_stream, stored_name, upload_stream, mime_type)
        return _mark_media_ready(media_id)
    except Exception as exc:
        try:
            await run_in_threadpool(storage.delete, stored_name)
        finally:
            _delete_media_record(media_id)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=503, detail="Penyimpanan media sedang tidak tersedia.") from exc


@app.get("/api/media")
def list_media():
    with core_database_connection() as conn:
        rows = conn.execute(text("SELECT * FROM media_assets WHERE upload_status = 'ready' ORDER BY id DESC LIMIT 200")).mappings().all()
    return {"items": [dict(row) for row in rows]}


@app.get("/api/media/{media_id}/file")
def get_media_file(media_id: int):
    with core_database_connection() as conn:
        row = conn.execute(text("SELECT * FROM media_assets WHERE id = :media_id AND upload_status = 'ready'"), {"media_id": media_id}).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Media tidak ditemukan.")
    storage = get_media_storage(MEDIA_ROOT)
    try:
        stream = storage.open_stream(row["stored_name"])
    except Exception as exc:
        raise HTTPException(status_code=404, detail="File media tidak ditemukan.") from exc

    def chunks():
        try:
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                yield chunk
        finally:
            stream.close()

    filename = quote(row["original_name"], safe="")
    return StreamingResponse(
        chunks(),
        media_type=row["mime_type"],
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )


class RenderRequest(BaseModel):
    media_id: int = Field(ge=1)
    aspect_ratio: Literal["9:16", "16:9"] = "9:16"
    audio_media_id: int | None = Field(default=None, ge=1)


def process_render_job(job_id: int, media_id: int, aspect_ratio: str, audio_media_id: int | None = None, owner_id: str | None = None):
    tenant_token = set_database_tenant(owner_id) if owner_id else None
    try:
        with core_database_connection() as conn:
            row = conn.execute(text("SELECT * FROM media_assets WHERE id = :media_id AND upload_status = 'ready'"), {"media_id": media_id}).mappings().first()
            audio_row = conn.execute(text("SELECT * FROM media_assets WHERE id = :media_id AND upload_status = 'ready'"), {"media_id": audio_media_id}).mappings().first() if audio_media_id else None
            conn.execute(text("UPDATE render_jobs SET status = 'processing', updated_at = CURRENT_TIMESTAMP WHERE id = :job_id"), {"job_id": job_id})
        if row is None or row["media_type"] != "video":
            with core_database_connection() as conn:
                conn.execute(text("UPDATE render_jobs SET status = 'failed', error_message = :error_message, updated_at = CURRENT_TIMESTAMP WHERE id = :job_id"),
                    {"error_message": "Sumber bukan video yang valid.", "job_id": job_id})
            return

        storage = get_media_storage(MEDIA_ROOT)
        output_key = tenant_object_key(owner_id, str(uuid4()), ".mp4")
        output_media_id = None
        try:
            with tempfile.TemporaryDirectory(prefix=f"uceng-render-{job_id}-") as temp_dir:
                workdir = Path(temp_dir)
                source = workdir / f"source{Path(row['original_name']).suffix.lower() or '.mp4'}"
                destination = workdir / "render-output.mp4"
                storage.download_to_path(row["stored_name"], source)
                voiceover = None
                if audio_media_id:
                    if audio_row is None or audio_row["media_type"] != "audio":
                        raise RuntimeError("File voice-over tidak tersedia pada workspace ini.")
                    voiceover = workdir / f"voiceover{Path(audio_row['original_name']).suffix.lower() or '.mp3'}"
                    storage.download_to_path(audio_row["stored_name"], voiceover)
                render_video_file(
                    source, destination, aspect_ratio, voiceover,
                    timeout_seconds=settings.render_job_timeout_seconds,
                )
                size_bytes = destination.stat().st_size
                with destination.open("rb") as output_stream:
                    output_sha256 = sha256_stream(output_stream)
                    output_media_id = _reserve_media_asset(
                        owner_id, f"uceng-render-{job_id}.mp4", output_key,
                        "video", "video/mp4", size_bytes, output_sha256,
                    )
                    storage.put_stream(output_key, output_stream, "video/mp4")
            with core_database_connection() as conn:
                conn.execute(
                    text("UPDATE media_assets SET upload_status = 'ready' WHERE id = :media_id"),
                    {"media_id": output_media_id},
                )
                conn.execute(text("UPDATE render_jobs SET status = 'completed', output_media_id = :output_media_id, updated_at = CURRENT_TIMESTAMP WHERE id = :job_id"),
                    {"output_media_id": output_media_id, "job_id": job_id})
        except Exception as exc:
            if output_media_id is not None:
                try:
                    storage.delete(output_key)
                finally:
                    _delete_media_record(output_media_id)
            with core_database_connection() as conn:
                conn.execute(text("UPDATE render_jobs SET status = 'failed', error_message = :error_message, updated_at = CURRENT_TIMESTAMP WHERE id = :job_id"),
                    {"error_message": str(exc)[:500], "job_id": job_id})
    finally:
        if tenant_token is not None:
            reset_database_tenant(tenant_token)


@app.post("/api/video/render", status_code=202)
def create_render(payload: RenderRequest, background_tasks: BackgroundTasks, request: Request):
    if not shutil.which("ffmpeg"):
        raise HTTPException(status_code=503, detail="FFmpeg belum terpasang pada server ini.")
    if payload.audio_media_id is not None:
        with core_database_connection() as conn:
            audio = conn.execute(text("SELECT * FROM media_assets WHERE id = :media_id AND upload_status = 'ready'"), {"media_id": payload.audio_media_id}).mappings().first()
        if audio is None:
            raise HTTPException(status_code=404, detail="File voice-over tidak ditemukan.")
        if audio["media_type"] != "audio":
            raise HTTPException(status_code=415, detail="Pilih file audio dari Media Library sebagai voice-over.")
    with core_database_connection() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:owner_id, 0))"),
                {"owner_id": request.state.user.id},
            )
        source = conn.execute(text("SELECT * FROM media_assets WHERE id = :media_id AND upload_status = 'ready'"), {"media_id": payload.media_id}).mappings().first()
        if source is None:
            raise HTTPException(status_code=404, detail="Media sumber tidak ditemukan.")
        if source["media_type"] != "video":
            raise HTTPException(status_code=415, detail="Pilih file video dari Media Library.")
        active_jobs = conn.execute(
            text("SELECT COUNT(*) FROM render_jobs WHERE status IN ('queued', 'processing')")
        ).scalar_one()
        if active_jobs >= settings.render_concurrent_jobs_per_user:
            raise HTTPException(
                status_code=429,
                detail="Batas render aktif per akun tercapai. Tunggu salah satu render selesai.",
            )
        job_id = conn.execute(text("""INSERT INTO render_jobs
            (source_media_id, audio_media_id, status, aspect_ratio)
            VALUES (:source_media_id, :audio_media_id, 'queued', :aspect_ratio) RETURNING id"""),
            {"source_media_id": payload.media_id, "audio_media_id": payload.audio_media_id,
             "aspect_ratio": payload.aspect_ratio}).scalar_one()
        if settings.database_url.strip():
            conn.execute(
                text("INSERT INTO render_queue (job_id, user_id) VALUES (:job_id, :user_id)"),
                {"job_id": job_id, "user_id": request.state.user.id},
            )
    if not settings.database_url.strip():
        background_tasks.add_task(process_render_job, job_id, payload.media_id, payload.aspect_ratio, payload.audio_media_id, request.state.user.id)
    return {"id": job_id, "status": "queued", "aspect_ratio": payload.aspect_ratio}


@app.get("/api/video/jobs")
def list_render_jobs():
    with core_database_connection() as conn:
        rows = conn.execute(text("""SELECT j.*, m.original_name AS source_name, o.original_name AS output_name
            FROM render_jobs j
            LEFT JOIN media_assets m ON m.id = j.source_media_id
            LEFT JOIN media_assets o ON o.id = j.output_media_id
            ORDER BY j.id DESC LIMIT 100""")).mappings().all()
    return {"items": [dict(row) for row in rows]}


@app.get("/api/video/jobs/{job_id}")
def get_render_job(job_id: int):
    with core_database_connection() as conn:
        row = conn.execute(text("""SELECT j.*, m.original_name AS source_name, o.original_name AS output_name
            FROM render_jobs j
            LEFT JOIN media_assets m ON m.id = j.source_media_id
            LEFT JOIN media_assets o ON o.id = j.output_media_id
            WHERE j.id = :job_id"""), {"job_id": job_id}).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Render job tidak ditemukan.")
    return dict(row)


class PublishingPackRequest(BaseModel):
    script_id: int = Field(ge=1)
    platform: Literal["youtube", "facebook"] = "youtube"


@app.post("/api/ai/publishing-pack", status_code=201)
def create_publishing_pack(payload: PublishingPackRequest):
    if not settings.gemini_api_key:
        raise HTTPException(status_code=503, detail="Gemini belum dikonfigurasi di server.")
    with core_database_connection() as conn:
        script = conn.execute(text("SELECT * FROM generated_scripts WHERE id = :script_id"), {"script_id": payload.script_id}).mappings().first()
    if script is None:
        raise HTTPException(status_code=404, detail="Draft naskah tidak ditemukan.")
    if payload.platform == "youtube":
        content_format = "youtube_long" if script["content_format"] == "youtube_long" else "youtube_short"
    else:
        content_format = "facebook_reel"
    try:
        pack = generate_publishing_pack(script["script_text"], payload.platform, content_format)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    with core_database_connection() as conn:
        row = conn.execute(text("""INSERT INTO publishing_packs (script_id, platform, pack_json)
            VALUES (:script_id, :platform, :pack_json) RETURNING id, script_id, platform, pack_json, created_at"""),
            {"script_id": payload.script_id, "platform": payload.platform,
             "pack_json": json.dumps(pack, ensure_ascii=False)}).mappings().one()
    result = dict(row)
    result["pack"] = json.loads(result.pop("pack_json"))
    return result


@app.get("/api/publishing/packs")
def list_publishing_packs():
    with core_database_connection() as conn:
        rows = conn.execute(text("SELECT id, script_id, platform, pack_json, created_at FROM publishing_packs ORDER BY id DESC LIMIT 100")).mappings().all()
    items = []
    for row in rows:
        item = dict(row)
        item["pack"] = json.loads(item.pop("pack_json"))
        items.append(item)
    return {"items": items}


class PublishingItemRequest(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    platform: Literal["youtube", "facebook"] 
    content_format: Literal["youtube_short", "facebook_reel", "youtube_long", "facebook_post"]
    caption: str = Field(default="", max_length=5000)
    scheduled_at: str = Field(min_length=10, max_length=40)
    status: Literal["draft", "scheduled", "ready"] = "draft"


class PublishingStatusRequest(BaseModel):
    status: Literal["draft", "scheduled", "ready"]


def validate_schedule(value: str):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="scheduled_at harus berupa ISO datetime.") from exc
    if parsed.tzinfo is None:
        raise HTTPException(status_code=422, detail="scheduled_at wajib menyertakan zona waktu.")
    return parsed.isoformat()


@app.post("/api/publishing/items", status_code=201)
def create_publishing_item(payload: PublishingItemRequest):
    scheduled_at = validate_schedule(payload.scheduled_at)
    with core_database_connection() as conn:
        row = conn.execute(text("""INSERT INTO publishing_items
            (title, platform, content_format, caption, scheduled_at, status)
            VALUES (:title, :platform, :content_format, :caption, :scheduled_at, :status) RETURNING *"""),
            {"title": payload.title.strip(), "platform": payload.platform, "content_format": payload.content_format,
             "caption": payload.caption.strip(), "scheduled_at": scheduled_at, "status": payload.status}).mappings().one()
    return dict(row)


@app.get("/api/publishing/items")
def list_publishing_items():
    with core_database_connection() as conn:
        rows = conn.execute(text("SELECT * FROM publishing_items ORDER BY scheduled_at ASC, id DESC LIMIT 300")).mappings().all()
    return {"items": [dict(row) for row in rows]}


@app.patch("/api/publishing/items/{item_id}")
def update_publishing_item(item_id: int, payload: PublishingStatusRequest):
    with core_database_connection() as conn:
        result = conn.execute(text("UPDATE publishing_items SET status = :status, updated_at = CURRENT_TIMESTAMP WHERE id = :item_id"),
            {"status": payload.status, "item_id": item_id})
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Jadwal publikasi tidak ditemukan.")
        row = conn.execute(text("SELECT * FROM publishing_items WHERE id = :item_id"), {"item_id": item_id}).mappings().one()
    return dict(row)


@app.get("/api/system/status")
def system_status():
    ffmpeg_path = shutil.which("ffmpeg")
    ffmpeg_version = None
    if ffmpeg_path:
        try:
            result = subprocess.run(
                [ffmpeg_path, "-version"], capture_output=True, text=True, timeout=5, check=False
            )
            if result.returncode == 0 and result.stdout:
                ffmpeg_version = result.stdout.splitlines()[0][:180]
        except Exception:
            ffmpeg_version = "Terpasang, versi tidak dapat dibaca"
    disk = shutil.disk_usage(MEDIA_ROOT.parent) if settings.media_storage_backend == "local" else None
    return {
        "app": settings.app_name,
        "database": "ok",
        "ai_configured": bool(settings.gemini_api_key),
        "gemini_model": settings.gemini_model,
        "ffmpeg_available": bool(ffmpeg_path),
        "ffmpeg_version": ffmpeg_version,
        "media_storage_backend": settings.media_storage_backend,
        "free_storage_bytes": disk.free if disk else None,
    }


class TTSRequest(BaseModel):
    text: str = Field(min_length=20, max_length=12000)
    voice: Literal["id-ID-GadisNeural", "id-ID-ArdiNeural"] = "id-ID-GadisNeural"


@app.post("/api/tts/generate", status_code=201)
async def create_voiceover(payload: TTSRequest, request: Request):
    text_value = payload.text.strip()
    if len(text_value) < 20:
        raise HTTPException(status_code=422, detail="Naskah suara minimal 20 karakter.")
    storage = get_media_storage(MEDIA_ROOT)
    stored_name = tenant_object_key(request.state.user.id, str(uuid4()), ".mp3")
    try:
        with tempfile.TemporaryDirectory(prefix="uceng-tts-") as temp_dir:
            destination = Path(temp_dir) / "voiceover.mp3"
            await synthesize_voice(text_value, payload.voice, destination)
            size_bytes = destination.stat().st_size
            with destination.open("rb") as digest_stream:
                sha256 = await run_in_threadpool(sha256_stream, digest_stream)
            media_id = _reserve_media_asset(
                request.state.user.id, f"voiceover-{payload.voice}.mp3",
                stored_name, "audio", "audio/mpeg", size_bytes, sha256,
            )
            try:
                with destination.open("rb") as stream:
                    await run_in_threadpool(storage.put_stream, stored_name, stream, "audio/mpeg")
                return _mark_media_ready(media_id)
            except Exception:
                await run_in_threadpool(storage.delete, stored_name)
                _delete_media_record(media_id)
                raise
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"TTS gagal: {str(exc)[:300]}") from exc
