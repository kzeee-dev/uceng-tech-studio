from typing import Literal

from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, HttpUrl

from .ai import generate_script, generate_ideas, generate_storyboard
from .config import settings
from .database import initialize_database, database_connection

app = FastAPI(title=settings.app_name, version="0.3.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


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
    initialize_database()


@app.get("/api/health")
def health():
    initialize_database()
    with database_connection() as conn:
        conn.execute("SELECT 1").fetchone()
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": "0.3.0",
        "database": "ok",
        "ai_configured": bool(settings.gemini_api_key),
    }


@app.get("/api/dashboard")
def dashboard():
    with database_connection() as conn:
        count = conn.execute("SELECT COUNT(*) AS total FROM projects").fetchone()["total"]
        scripts = conn.execute("SELECT COUNT(*) AS total FROM generated_scripts").fetchone()["total"]
    return {
        "projects": count,
        "saved_scripts": scripts,
        "pipeline": "foundation",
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
    with database_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO generated_scripts
            (title, topic, content_format, duration_seconds, tone, script_text)
            VALUES (?, ?, ?, ?, ?, ?)""",
            (
                title,
                payload.topic.strip(),
                payload.content_format,
                payload.duration_seconds,
                payload.tone.strip(),
                payload.script.strip(),
            ),
        )
        row = conn.execute(
            "SELECT id, title, topic, content_format, duration_seconds, tone, script_text, created_at FROM generated_scripts WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
    return dict(row)


@app.get("/api/scripts")
def list_scripts():
    with database_connection() as conn:
        rows = conn.execute(
            "SELECT id, title, topic, content_format, duration_seconds, tone, script_text, created_at FROM generated_scripts ORDER BY id DESC LIMIT 100"
        ).fetchall()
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
    with database_connection() as conn:
        for idea in ideas:
            cursor = conn.execute(
                """INSERT INTO trend_ideas
                (title, angle, audience, content_format, hook, validation_note, niche, source_type)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'ai_idea')""",
                (idea["title"], idea["angle"], idea["audience"], idea["format"],
                 idea["hook"], idea["validation_note"], payload.niche.strip()),
            )
            row = conn.execute("SELECT * FROM trend_ideas WHERE id = ?", (cursor.lastrowid,)).fetchone()
            saved.append(dict(row))
    return {"items": saved, "kind": "ai_ideas_not_live_trends", "model": settings.gemini_model}


@app.get("/api/ideas")
def list_ideas():
    with database_connection() as conn:
        rows = conn.execute("SELECT * FROM trend_ideas ORDER BY id DESC LIMIT 100").fetchall()
    return {"items": [dict(row) for row in rows]}


class ResearchSourceRequest(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    source_url: HttpUrl
    notes: str = Field(default="", max_length=3000)


@app.post("/api/research/sources", status_code=201)
def add_research_source(payload: ResearchSourceRequest):
    with database_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO research_sources (title, source_url, notes) VALUES (?, ?, ?)",
            (payload.title.strip(), str(payload.source_url), payload.notes.strip()),
        )
        row = conn.execute("SELECT * FROM research_sources WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return dict(row)


@app.get("/api/research/sources")
def list_research_sources():
    with database_connection() as conn:
        rows = conn.execute("SELECT * FROM research_sources ORDER BY id DESC LIMIT 200").fetchall()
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
    with database_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO storyboards (script_id, title, storyboard_json) VALUES (?, ?, ?)",
            (payload.script_id, payload.title.strip(), json.dumps(scenes, ensure_ascii=False)),
        )
        row = conn.execute("SELECT * FROM storyboards WHERE id = ?", (cursor.lastrowid,)).fetchone()
    result = dict(row)
    result["scenes"] = scenes
    return result


@app.get("/api/storyboards")
def list_storyboards():
    import json
    with database_connection() as conn:
        rows = conn.execute("SELECT * FROM storyboards ORDER BY id DESC LIMIT 100").fetchall()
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


@app.post("/api/media", status_code=201)
async def upload_media(file: UploadFile = File(...)):
    original_name = Path(file.filename or "upload").name[:240]
    suffix = Path(original_name).suffix.lower()
    if suffix not in ALLOWED_MEDIA_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Format media belum didukung.")
    media_type = "image" if suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif"} else (
        "video" if suffix in {".mp4", ".mov", ".m4v", ".webm"} else "audio"
    )
    content = await file.read(MAX_MEDIA_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="File kosong.")
    if len(content) > MAX_MEDIA_BYTES:
        raise HTTPException(status_code=413, detail="Ukuran file maksimal 100 MB.")
    MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid4().hex}{suffix}"
    destination = MEDIA_ROOT / stored_name
    destination.write_bytes(content)
    with database_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO media_assets (original_name, stored_name, media_type, mime_type, size_bytes) VALUES (?, ?, ?, ?, ?)",
            (original_name, stored_name, media_type, file.content_type or "application/octet-stream", len(content)),
        )
        row = conn.execute("SELECT * FROM media_assets WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return dict(row)


@app.get("/api/media")
def list_media():
    with database_connection() as conn:
        rows = conn.execute("SELECT * FROM media_assets ORDER BY id DESC LIMIT 200").fetchall()
    return {"items": [dict(row) for row in rows]}


@app.get("/api/media/{media_id}/file")
def get_media_file(media_id: int):
    with database_connection() as conn:
        row = conn.execute("SELECT * FROM media_assets WHERE id = ?", (media_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Media tidak ditemukan.")
    path = MEDIA_ROOT / row["stored_name"]
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File media tidak ditemukan.")
    return FileResponse(path, media_type=row["mime_type"], filename=row["original_name"])
