# CP-14 — Downloadable Build Bundle

## Delivered
- CI package job runs after backend tests and frontend build succeed.
- Uploads the clean `bundle/` directory as a downloadable GitHub Actions artifact named `uceng-tech-studio-v0.5.0` (GitHub provides the ZIP download).
- Bundle includes backend source/tests/requirements, frontend source/public assets/production dist, scripts, checkpoints, README, and .gitignore.
- Bundle excludes virtual environments, node_modules, runtime databases, media files, and local secrets.
- Includes `scripts/generate-icons.py` and generated PNG icons in the production build.
- Includes the npm lockfile generated during the reproducible package build.
- Artifact upload explicitly includes hidden safe files such as `.env.example` and `.gitignore`; no real `.env` is copied.
- GitHub Actions uploads the ZIP as a 30-day artifact named `uceng-tech-studio-v0.5.0`.

## Verification
- CI must show backend, frontend, and package jobs successful.
- Artifact ZIP was downloaded and inspected: backend/frontend sources, production `dist`, scripts, and CP-01–CP-14 were present; no real `.env` was present.
- Hidden-file upload is enabled so `.env.example` and `.gitignore` are preserved in the final artifact.
- Artifact should be downloaded from the Actions run by an authenticated repository collaborator.
