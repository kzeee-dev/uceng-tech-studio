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
**PASS — CI VERIFIED**
- Backend tests, frontend production build, and package job all passed in GitHub Actions run 47859802845.
- Artifact `uceng-tech-studio-v0.5.0` was downloaded and inspected: 61 entries, frontend production `dist`, backend source/tests, scripts, npm lockfile, `.env.example`, `.gitignore`, and CP-01–CP-15 are present.
- Verified that no real `.env` or API secret is present. Generated PNG icons have exact 192×192 and 512×512 dimensions.
- Artifact SHA-256: `7f873f8dbec015b84b2e086a1f1479927521a562ecbd53473c2769e963a8e8f5`.
- Artifact is available for 30 days from the Actions run.
