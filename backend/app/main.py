from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .ai import generate_script
from .config import settings
from .database import initialize_database, database_connection

app = FastAPI(title=settings.app_name, version="0.2.0")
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
        "version": "0.2.0",
        "database": "ok",
        "ai_configured": bool(settings.gemini_api_key),
    }


@app.get("/api/dashboard")
def dashboard():
    with database_connection() as conn:
        count = conn.execute("SELECT COUNT(*) AS total FROM projects").fetchone()["total"]
    return {
        "projects": count,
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
