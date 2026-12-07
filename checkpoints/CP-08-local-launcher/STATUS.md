# CP-08 — Local Launcher

## Purpose
Provide a repeatable way to install dependencies and open the creator dashboard locally on Ubuntu/Debian, including Ubuntu inside Termux PRoot.

## Delivered
- `scripts/setup-ubuntu.sh`: installs Python, venv/pip, Node.js/npm, FFmpeg, and project dependencies.
- `scripts/start-local.sh`: starts FastAPI on 127.0.0.1:8765 and serves the production Vite preview on 0.0.0.0:5173 with `/api` proxy; Ctrl+C stops the backend process.
- Setup generates Android PWA icons, installs frontend dependencies, and builds the production PWA.
- `backend/.env.example`: local Gemini environment template.
- `scripts/configure-gemini.sh`: hidden interactive key prompt writes a permission-restricted local `.env` without echoing the key.
- Root `.gitignore` excludes `.env` while allowing the example template.

## Use
From the repository root:
1. `bash scripts/setup-ubuntu.sh`
2. Run `bash scripts/configure-gemini.sh` and enter the key at the hidden prompt if Gemini features are needed.
3. `bash scripts/start-local.sh`
4. Open `http://127.0.0.1:5173` on the same device. In Android Chrome, install/add to home screen if offered.

## Verification and limitations
**PASS — CI VERIFIED**
- Backend tests, PWA icon generation, and frontend production build passed in GitHub Actions run 47859609577.
- Launcher scripts were reviewed but have not yet been executed on the user's phone. Android/PRoot runtime, FFmpeg codec availability, and live Gemini requests still require device verification.
- GitHub Actions secrets are not automatically available to this local process.
