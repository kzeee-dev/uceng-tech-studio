# CP-16 — Public Beta Multi-User Readiness

**Status:** CP-16A COMPLETE — route/data inventory committed. CP-16B–16E remain NOT STARTED.  
**Working branch:** `feature/public-beta-multiuser`  
**Base branch:** `feature/intelligent-content-style-engine`

## Goal

Prepare UCENG TECH STUDIO for invited public-beta users with independent accounts and strictly isolated workspaces. Each user must only access their own scripts, ideas, research sources, storyboards, media, renders, publishing plans, style presets, and production records. The platform owner retains a separate administrator role.

## Verified baseline (repository inspection)

- Frontend: React 19 + TypeScript + Vite.
- Backend: FastAPI.
- Persistence: SQLite via `backend/app/database.py`.
- Media files: local filesystem under `backend/data/media`.
- The local launcher proxies frontend requests to FastAPI; PWA API-backed features require the local backend.
- `backend/app/main.py`, `style_engine.py`, `style_recommender.py`, and `production_qa.py` were inspected.
- The route-to-data policy inventory is recorded in `ROUTE-INVENTORY.md`.
- All inspected user-data and production endpoints currently lack verified account authentication and tenant ownership enforcement.
- The existing health endpoint reports only a boolean for Gemini configuration; secrets must remain server-side.

## Security blockers

1. No verified user registration/login/session enforcement across the API.
2. No ownership column or per-user authorization on the inspected SQLite tables and queries.
3. Media file retrieval and render-job operations are not yet shown to enforce ownership.
4. AI endpoints have no verified per-user quota/rate limiting.
5. Local SQLite and media filesystem are not suitable as ephemeral public-host storage. Persistent storage and backup/restore behavior must be designed before deployment.
6. CORS currently allows only localhost origins and must be configured for the final deployed frontend origin.
7. Admin ownership and recovery controls have not yet been implemented.

## Target architecture

- Supabase Auth for registration, login, email verification, password reset, and session identity.
- Backend verifies Supabase-issued access tokens on every protected request; browser-supplied user IDs are never trusted.
- PostgreSQL as the production database, with a server-side migration path and explicit ownership for every user-owned row.
- Row Level Security as defense in depth where direct client database access is used; privileged server credentials remain server-only.
- Object storage for uploaded and rendered media, with authorization checks and size/type limits.
- Server-side Gemini key only, per-account request quotas, and abuse controls.
- A bootstrap owner/admin mechanism that does not allow public self-promotion.
- Public beta remains invite/controlled rollout until isolation, backup, quota, and recovery tests pass.

## Required implementation sequence

### CP-16A — Route and data inventory — COMPLETE
- Inspected the main API and all three routers included by the current app entry point.
- Mapped inspected routes to data and security policies in `ROUTE-INVENTORY.md`.
- Identified the global channel identity singleton and all user-owned tables requiring ownership migration.
- Full inventory of every route is documented; no authorization code has been changed yet.

### CP-16B — Authentication foundation
- Add server-side JWT verification against the configured Supabase project.
- Add a typed authenticated-user dependency and reject missing/invalid/expired tokens.
- Add frontend auth state, sign-up, sign-in, sign-out, password reset, and protected workspace routing.
- Keep secrets out of Vite-prefixed variables and browser bundles.

### CP-16C — Ownership and isolation
- Add owner identity to all user-owned tables and media objects.
- Update every query, join, update, delete, render worker, and file-serving path to scope by authenticated owner.
- Prevent IDOR by verifying ownership before accessing any resource by numeric ID.
- Add tests proving user A cannot read, mutate, render, or download user B's records.

### CP-16D — Production persistence and operations
- Migrate to PostgreSQL with versioned migrations.
- Move media to durable object storage; do not rely on ephemeral container disk.
- Add backups, restore verification, file quotas, retention policy, and cleanup.
- Add per-user AI quotas and global abuse/rate limits.

### CP-16E — Deployment and beta gate
- Configure production CORS, HTTPS, environment secrets, health checks, and logs without secrets.
- Deploy staging first.
- Run two-account isolation tests, upload/download tests, render tests, restart/persistence tests, and quota tests.
- Publish the public link only after the release gate is green.

## Acceptance criteria

- A new user can register, verify email, sign in, reset password, and sign out.
- Every protected API route rejects anonymous requests.
- Two independently registered accounts cannot discover or access each other's records or files, including by guessing IDs.
- Owner/admin permissions are explicit and cannot be self-assigned.
- Data and media persist across deploy/restart; backup restore is tested.
- Gemini key is never exposed to the frontend or logs.
- AI quotas and upload/storage limits are enforced server-side.
- CI tests and deployment smoke tests pass before inviting users.

## Recovery and safety

- Work is isolated on `feature/public-beta-multiuser`; the existing feature branch is not modified by this checkpoint.
- Do not deploy this branch as a public service while any security blocker remains.
- Do not migrate or delete the owner's existing local SQLite data without a verified backup and explicit migration validation.
- CP-16A audit branch commit: `34d55d324f70dab6b3c683240c9f9a18f1336226` (route inventory); preceding checkpoint commit: `1eafde49df3cb644e2f4f89909d0bdeb4515198a`.
- Record each implementation stage, test result, commit, and rollback path in this checkpoint before advancing.
