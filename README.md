# UCENG TECH STUDIO

Local-first AI content production studio for Indonesian technology, apps, and AI creators.

## Current implementation
- Responsive React + TypeScript + Vite creator dashboard.
- Python + FastAPI backend and SQLite metadata.
- Gemini-powered Indonesian AI Script Studio with draft saving.
- Gemini Trend Radar brainstorming; ideas are editorial suggestions, not verified live trends.
- Research Source Library stores reference URLs and notes with an explicit unverified status.
- Gemini Storyboard generator creates scene plans with narration, visual direction, screen text, duration, and asset prompts.
- Voice Studio generates Indonesian neural voice-over MP3 files with Gadis or Ardi voices and saves them to Media Library; this requires internet access from the backend.
- Local Media Library stores common image, video, and audio assets (maximum 100 MB per upload).
- Video Factory renders one uploaded video into 9:16 (1080x1920) or 16:9 (1920x1080) MP4 using FFmpeg; it can retain source audio or replace it with a generated Voice Studio MP3. Output is saved back into Media Library.
- Gemini Publishing Pack generates platform-specific titles, descriptions, captions, hashtags, tags, pinned comments, and thumbnail prompts from saved scripts. Publishing Planner stores the reviewed output as Facebook/YouTube plans and schedule timestamps; it does not publish automatically.
- Overview dashboard shows live SQLite counts for scripts, editorial ideas, video assets, completed renders, and publishing plans.
- System Settings reports backend/database, Gemini configuration (boolean only), FFmpeg availability/version, and free storage without exposing API keys.
- Installable PWA manifest with 192px/512px icons and an offline app-shell service worker allows adding the dashboard to the Android home screen. The static shell can reopen offline, but API-backed features still require the local backend.

## Requirements
- Python 3.11+ and Node.js/npm.
- FFmpeg installed and available on the backend process PATH for video rendering.
- A Gemini API key configured locally for AI generation.

## Configuration
Set `GEMINI_API_KEY` in the backend process environment or in a local `backend/.env` file. Never commit `.env` or expose the key in frontend code. GitHub Actions repository secrets are not automatically injected into a local backend process.
Optional model setting: `GEMINI_MODEL`.

## Downloadable build bundle

Each successful GitHub Actions run publishes a clean ZIP artifact named `uceng-tech-studio-v0.5.0` (frontend production build plus backend source, tests, scripts, and checkpoints; no `.env` secrets). Open the latest successful run in **Actions → CI**, download the artifact, and extract it before running the setup script below.

## Quick start on Ubuntu / Debian / Termux PRoot

From the repository root, run the installer once:

```bash
bash scripts/setup-ubuntu.sh
```

To configure Gemini without showing the key on screen, run `bash scripts/configure-gemini.sh` and enter it at the hidden prompt. This writes only to the ignored local `backend/.env`; it does not modify GitHub Secrets. Then start both servers:

```bash
bash scripts/start-local.sh
```

The launcher serves the production Vite preview (not the development server) at `http://127.0.0.1:5173`, with `/api` proxied to FastAPI so the PWA service worker and installable manifest work together. Open this address in the same device browser. In Android Chrome, open the menu and choose **Install app** or **Add to Home screen** if offered. This installs a PWA shortcut, not a native APK; both local servers must remain running. Press Ctrl+C in the terminal to stop. The API health check is `http://127.0.0.1:8765/api/health`.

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
Open the Vite URL shown in the terminal (normally http://localhost:5173). The frontend development server must proxy `/api` to the backend at port 8765.

## Checkpoints
- CP-01: project foundation — CI verified.
- CP-02: Gemini AI Script Studio — CI verified; live Gemini runtime verification pending.
- CP-03: Trend Radar — CI verified; editorial ideas are not live trend measurements.
- CP-04: Research Source Library — CI verified; sources are stored but not automatically verified.
- CP-05: Gemini Storyboard — CI verified.
- CP-06: Local Media Library — CI verified.
- CP-07: FFmpeg Video Factory — see `checkpoints/CP-07-video-factory/STATUS.md`.
- CP-08: local Ubuntu / PRoot setup and launcher — see `checkpoints/CP-08-local-launcher/STATUS.md`.
- CP-09: Publishing Planner and system diagnostics — see `checkpoints/CP-09-publishing-settings/STATUS.md`.
- CP-10: installable PWA shell — see `checkpoints/CP-10-pwa-install/STATUS.md`.
- CP-11: Indonesian Voice Studio — see `checkpoints/CP-11-voice-studio/STATUS.md`.
- CP-12: frontend dependency security baseline — npm audit reports zero vulnerabilities; see `checkpoints/CP-12-security-baseline/STATUS.md`.
- CP-13: live dashboard metrics — see `checkpoints/CP-13-live-dashboard/STATUS.md`.
- CP-14: downloadable build bundle — see `checkpoints/CP-14-release-bundle/STATUS.md`.
- CP-15: Gemini Publishing Pack — see `checkpoints/CP-15-publishing-pack/STATUS.md`.

See `checkpoints/` for stage status and recovery notes.


## Local Whisper transcription (CPU + Vulkan)

The backend exposes `GET /api/whisper/status` and `POST /api/whisper/transcribe`. The transcription endpoint accepts audio/video multipart uploads up to 100 MB and normalizes media to 16 kHz mono WAV through FFmpeg before calling whisper.cpp.

Build the optional Vulkan-enabled CLI on Ubuntu/Debian:

```bash
bash scripts/build-whisper.sh
```

Download a multilingual whisper.cpp model (for example, a quantized `small` model) into a persistent local model directory. Configure the local, ignored `backend/.env`:

```dotenv
WHISPER_CLI=/absolute/path/to/uceng-tech-studio/.local/whisper/bin/whisper-cli
WHISPER_MODEL_PATH=/absolute/path/to/ggml-small-q5_1.bin
WHISPER_BACKEND=auto
```

Supported request backends are `auto`, `cpu`, and `vulkan`. Explicit Vulkan requests are rejected unless the selected binary was built by the Vulkan build script. Auto mode attempts Vulkan for a Vulkan build and retries on CPU if GPU execution fails. CPU mode always passes whisper.cpp's no-GPU flag. The actual active backend is returned with the transcript.

**Hardware caveat:** Vulkan compilation is not proof that a device driver is available. Mali-G78 Vulkan access from Android Ubuntu PRoot must be verified on the target phone; if the Vulkan loader/driver cannot be reached, use CPU mode. No CUDA or NVIDIA packages are required. The Voice Studio page exposes local transcription controls for file upload, language selection, and Auto/CPU/Vulkan execution. The UI reads engine/model readiness from the backend before enabling transcription.
