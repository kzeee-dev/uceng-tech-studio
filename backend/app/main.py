from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .database import initialize_database, database_connection

app=FastAPI(title=settings.app_name, version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173","http://127.0.0.1:5173"], allow_credentials=True, allow_methods=["GET","POST"], allow_headers=["*"])

@app.on_event("startup")
def startup():
    initialize_database()

@app.get("/api/health")
def health():
    initialize_database()
    with database_connection() as conn:
        conn.execute("SELECT 1").fetchone()
    return {"status":"ok","app":settings.app_name,"version":"0.1.0","database":"ok"}

@app.get("/api/dashboard")
def dashboard():
    with database_connection() as conn:
        count=conn.execute("SELECT COUNT(*) AS total FROM projects").fetchone()["total"]
    return {"projects":count,"pipeline":"foundation","ai_configured":bool(settings.gemini_api_key)}
