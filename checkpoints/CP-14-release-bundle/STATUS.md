# CP-14 — Downloadable Build Bundle

## Delivered
- CI package job runs after backend tests and frontend build succeed.
- Uploads the clean `bundle/` directory as a downloadable GitHub Actions artifact named `uceng-tech-studio-v0.5.0` (GitHub provides the ZIP download).
- Bundle includes backend source/tests/requirements, frontend source/public assets/production dist, scripts, checkpoints, README, and .gitignore.
- Bundle excludes virtual environments, node_modules, runtime databases, media files, and local secrets.
- GitHub Actions uploads the ZIP as a 30-day artifact named `uceng-tech-studio-v0.5.0`.

## Verification
- CI must show backend, frontend, and package jobs successful.
- Artifact should be downloaded from the Actions run by an authenticated repository collaborator.
