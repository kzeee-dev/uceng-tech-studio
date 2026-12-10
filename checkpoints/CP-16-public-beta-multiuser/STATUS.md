# CP-16 — Public Beta Multi-User Readiness

**Status:** CP-16A COMPLETE; CP-16B AUTHENTICATION FOUNDATION IN PROGRESS. CP-16C–16E NOT STARTED.  
**Working branch:** `feature/public-beta-multiuser`  
**Base branch:** `feature/intelligent-content-style-engine`

## Goal

Prepare UCENG TECH STUDIO for invited public-beta users with independent accounts and strictly isolated workspaces. Each user must only access their own scripts, ideas, research sources, storyboards, media, renders, publishing plans, style presets, and production records. The platform owner retains a separate administrator role.

## Verified baseline

- Frontend: React 19 + TypeScript + Vite.
- Backend: FastAPI.
- Persistence: SQLite via `backend/app/database.py`.
- Media files: local filesystem under `backend/data/media`.
- The route-to-data policy inventory is recorded in `ROUTE-INVENTORY.md`.
- Existing data routes do not yet enforce verified account authentication or tenant ownership.
- Existing local SQLite and media filesystem are not production-safe for ephemeral hosting.

## CP-16A — Route and data inventory — COMPLETE

- Inspected `main.py` and the three included routers.
- Mapped routes and ownership requirements in `ROUTE-INVENTORY.md`.
- Identified the global channel identity singleton and user-owned tables requiring migration.
- No existing feature branch was changed.

## CP-16B — Authentication foundation — IN PROGRESS

### Implemented in this stage

- Added `backend/app/auth.py` with a typed `AuthenticatedUser` and `get_current_user` dependency.
- Bearer tokens are validated server-to-server against Supabase Auth's `/auth/v1/user` endpoint. The API does not accept a user ID from the browser as identity.
- Missing/malformed/expired tokens are rejected; unavailable or misconfigured auth service fails closed with 503.
- Added `SUPABASE_URL` and `SUPABASE_ANON_KEY` backend settings. The anon key is not a service-role secret; no secret is added to frontend build variables.
- `httpx` is already pinned in backend requirements, so no new dependency is needed.

### Not yet complete — do not deploy

- The dependency has not yet been attached to every protected route/router.
- Frontend registration, login, logout, password reset, session persistence, and bearer-token API transport are not yet implemented.
- No authorization or tenant ownership is claimed by this foundation alone.
- Route enforcement must be applied comprehensively in a subsequent change, followed by anonymous/expired-token tests.

## CP-16C — Ownership and isolation — NOT STARTED

- Add owner identity to every user-owned row and media object.
- Scope every query, join, update, delete, render worker, and file-serving path by verified owner.
- Add two-account IDOR and cross-tenant regression tests.

## CP-16D — Production persistence and operations — NOT STARTED

- Move production data to PostgreSQL and media to durable object storage.
- Add backups, restore verification, file quotas, retention, and server-side AI/global abuse limits.

## CP-16E — Deployment and beta gate — NOT STARTED

- Configure production CORS, HTTPS, secrets, health checks, and safe logs.
- Deploy staging only after auth and isolation tests pass.
- Publish a public link only after persistence, quota, restore, and two-account tests are green.

## Acceptance criteria

- Users can register, verify email, sign in, reset password, and sign out.
- Every protected API route rejects anonymous requests.
- Two accounts cannot access each other's records or files, including by guessing IDs.
- Admin role cannot be self-assigned.
- Data and media persist across redeploys and backup restore is tested.
- Gemini key is never exposed to the frontend or logs.
- AI quotas and upload/storage limits are enforced server-side.
- CI and deployment smoke tests pass before inviting users.

## Recovery and safety

- All work stays on `feature/public-beta-multiuser`; the source feature branch remains untouched.
- Do not deploy while any security blocker remains.
- Do not migrate/delete local owner data without a verified backup and explicit owner mapping.
- CP-16A route inventory commit: `34d55d324f70dab6b3c683240c9f9a18f1336226`.
