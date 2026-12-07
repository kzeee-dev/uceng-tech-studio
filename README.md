# UCENG TECH STUDIO

Local-first AI content production studio for Indonesian technology, apps, and AI creators.

## Foundation
- React + TypeScript + Vite dashboard
- Python + FastAPI backend
- SQLite project metadata
- Gemini API adapter planned; configure GEMINI_API_KEY server-side
- Local media and FFmpeg pipeline planned

Research and Gemini require internet access. Public publishing remains approval-gated. Never commit API keys.

## Run backend
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && uvicorn app.main:app --reload --host 127.0.0.1 --port 8765

## Run frontend
cd frontend && npm install && npm run dev

See checkpoints/CP-01-foundation/STATUS.md.