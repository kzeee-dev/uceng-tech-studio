# UCENG TECH STUDIO

Local-first AI content production studio for Indonesian technology, apps, and AI creators.

## Current implementation
- Responsive React + TypeScript + Vite creator dashboard.
- Python + FastAPI backend and SQLite metadata.
- Gemini-powered Indonesian AI Script Studio: topic, format, duration, tone, hook, voice-over, scene directions, on-screen text, and CTA.
- Script generation is a draft workflow; review facts before production.
- Gemini idea brainstorming with persistent SQLite Trend Radar library; suggestions are labeled as editorial ideas, not verified live trends.
- Research source library stores reference URLs and fact-check notes with an explicit unverified status.\n- Gemini storyboard generator converts a saved script into scene plans with narration, visual direction, on-screen text, duration, and asset prompts; results persist in SQLite.\n- Local media library accepts common image, video, and audio formats up to 100 MB per file, stores assets under backend local data storage, and supports listing and preview/download.
- Publishing remains approval-gated. No public post is sent automatically.

## Planned production modules
Automated source-content verification, FFmpeg video factory, publishing planner, and analytics.

## Configuration
Set `GEMINI_API_KEY` in the backend process environment or in a local `backend/.env` file. Never commit `.env` or expose the key in frontend code. GitHub Actions repository secrets are not automatically injected into a local backend process.

Optional model setting: `GEMINI_MODEL` (default: `gemini-3.8-flash`).

## Run backend
```bash
cd backend
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8765
```

## Run frontend
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open the Vite URL shown in the terminal (normally http://localhost:5173). The Vite development server proxies `/api` requests to the backend on port 8765.

## Checkpoints
- CP-01: foundation — CI verified; real device/browser verification outstanding.
- CP-02: Gemini AI Script Studio — UI/API integration CI verified; live Gemini runtime verification outstanding; generated scripts are stored in local SQLite.

See `checkpoints/` for status and recovery notes.
