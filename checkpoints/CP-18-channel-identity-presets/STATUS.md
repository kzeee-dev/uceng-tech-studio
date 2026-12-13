# CP-18 — Persistent Channel Identity and Custom Presets

Status: **IMPLEMENTED — AUTOMATED CI VALIDATION PASS**

## Scope implemented
- Added backward-compatible SQLite tables for a single local channel identity and user-created style presets. Existing tables and records are not rewritten.
- Added a default UCENG TECH identity with channel voice, audience, topic categories, default canvas, narrative and visual profile IDs, subtitle rule, palette, typography, logo/watermark guidance, and explicit locked fields.
- Added GET/PUT endpoints for channel identity.
- Added list/create/update/delete endpoints for custom reusable style presets.
- Added validation that preset style IDs exist in the curated catalogs.
- Extended Muse Production Pack generation to enforce locked canvas, palette, subtitle, branding, typography, and brand-voice rules.
- Added a Style & Muse editor for channel identity, lock toggles, saving identity, creating reusable presets, applying a saved preset, and passing identity into the manual Muse pack.
- Expanded CORS methods to support PUT and DELETE from the local frontend.

## API
- GET /api/channel-identity
- PUT /api/channel-identity
- GET /api/styles/custom-presets
- POST /api/styles/custom-presets
- PUT /api/styles/custom-presets/{preset_id}
- DELETE /api/styles/custom-presets/{preset_id}

## Data safety
- New tables use CREATE TABLE IF NOT EXISTS; no destructive migration or table replacement.
- Identity is a single local record (id=1); custom presets are independent records.
- Muse still receives no direct API request. The app only builds a prompt for manual copy/paste.
- Saved preset overrides are metadata for future extension; only channel_identity values and selected narrative/visual IDs are currently applied by the frontend.
- Context-aware AI rewriting and automatic topic-to-style ranking are not implemented yet.

## Verification
GitHub Actions run [#48329836795](https://github.com/kzeee-dev/uceng-tech-studio/actions/runs/48329836795) passed on commit `f6b595e35b2f10262fe42497af9bd8e2cff9f33d`:
- Backend pytest: PASS (46 tests total)
- Frontend TypeScript + Vite production build: PASS
- Clean source package assembly: PASS
- Artifact upload: PASS

Artifact: `uceng-tech-studio-v0.5.0` (204,552 bytes)
SHA-256: `bd8c0c226b890eb5ed0cd27d73cab5090a9259819c62da52bb22e3760d1db3e8`
Expires: 2027-01-08.

On-device UI and persistence smoke tests remain required. This artifact is a source package, not an APK.
