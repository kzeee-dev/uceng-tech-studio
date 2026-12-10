# CP-16 — Public Beta Multi-User Readiness

**Status:** CP-16A COMPLETE; CP-16B IMPLEMENTED; CP-16C SINGLE-INSTANCE ISOLATION IMPLEMENTED — AUTOMATED VERIFICATION PENDING. CP-16D–16E NOT STARTED.  
**Working branch:** `feature/public-beta-multiuser`  
**Base branch:** `feature/intelligent-content-style-engine`

## Goal

Prepare UCENG TECH STUDIO for invited public-beta users with independent accounts and strictly isolated workspaces. Each tester has a separate account and private workspace.

## CP-16A — Route and data inventory — COMPLETE

- Inspected the FastAPI entry point and included routers.
- Mapped routes and ownership requirements in `ROUTE-INVENTORY.md`.
- Identified the global channel identity singleton and user-owned tables requiring migration.

## CP-16B — Authentication foundation and frontend — IMPLEMENTED

- Added server-side Supabase bearer-token verification at `backend/app/auth.py`.
- User identity is taken only from the verified Supabase response and must be a UUID.
- API middleware protects all `/api/*` endpoints except health and immutable/stateless style catalog/recommendation endpoints.
- Missing, malformed, expired, or unverifiable sessions fail closed. Middleware returns proper JSON 401/503 responses.
- Added frontend email/password registration, login, logout, password recovery, session persistence, refresh-token renewal, and bearer-token injection for API calls in `frontend/src/AuthGate.tsx`.
- Added frontend and backend environment templates. Only the public Supabase anon/publishable key is used in the browser; Gemini remains backend-only.
- Added Supabase configuration guide at `SUPABASE-SETUP.md`.

## CP-16C — Account data isolation — SINGLE-INSTANCE IMPLEMENTED

- Each verified Supabase UUID selects a separate SQLite database file under the configured database directory's `tenants/` folder.
- All existing application database calls (including channel identity, custom presets, visual asset plans, production QA, drafts, research, publishing, media metadata, and render jobs) use the active tenant database through the shared database connection function.
- The existing local owner database is not implicitly exposed to new accounts and is not migrated or overwritten.
- Media binaries remain in the shared local media directory, but every media lookup is resolved through the requesting account's isolated database. Stored filenames are generated UUIDs.
- Background render jobs explicitly re-enter the originating account's database context before reading or writing records.
- Added tests for unique tenant database paths and cross-account script isolation.

### Important boundary

This is an interim **single-instance SQLite isolation model**, not the final production data architecture. It requires a persistent local volume and a single application instance. It is not suitable for horizontally scaled or ephemeral hosting. PostgreSQL and durable object storage remain required for production rollout.

## Verification status — NOT YET VERIFIED

- Automated tests have been authored but have not been executed in this environment.
- Frontend TypeScript/build has not been executed in this environment.
- CI workflow was updated to include this beta branch, but no workflow run is currently visible.
- No real Supabase project credentials have been configured or tested.
- No real two-account end-to-end test has been performed.
- CORS remains localhost-only and must be configured for the production frontend origin.

Do not announce the app as public-beta ready or invite testers until backend tests, frontend build, real Supabase registration/login, and two-account tests pass.

## CP-16D — Production persistence and operations — NOT STARTED

- Migrate tenant databases to PostgreSQL with versioned migrations.
- Move media to durable object storage with private access controls.
- Add backup/restore verification, storage quotas, retention, per-user AI quotas, and global rate/abuse limits.
- Design a verified migration path for the existing local owner's SQLite data.

## CP-16E — Deployment and beta gate — NOT STARTED

- Configure HTTPS, exact CORS origin, secrets, health checks, and safe logs.
- Deploy staging on durable infrastructure.
- Test two independent accounts across every API, including media upload/download, renders, Muse production plans, presets, and QA reviews.
- Test restart, backup/restore, quotas, and failure recovery.
- Publish the public link only after all release gates pass.

## Acceptance criteria

- Users can register, verify email, sign in, reset password, and sign out.
- Every protected API route rejects anonymous requests.
- Two accounts cannot read, mutate, render, or download each other's records or files.
- Admin role cannot be self-assigned.
- Data and media persist across restarts and backup restore is tested.
- Gemini key is never exposed to the frontend or logs.
- AI quotas and upload/storage limits are enforced server-side.
- CI and deployment smoke tests pass before inviting users.

## Recovery and safety

- All work stays on `feature/public-beta-multiuser`; the original feature branch remains untouched.
- Do not deploy while any verification or persistence blocker remains.
- Do not migrate/delete local owner data without a verified backup and explicit owner mapping.
- CP-16B server auth module: `329d548bd67a671bdc5c0d33a6574bf0cdf3bcdf`.
- CP-16B frontend account UI: `3591a7d2349f81853ce9884c4c55de182988afc3`.
- CP-16C tenant database isolation: `9f6a83b60eb45623f66e8ee99e7a6b7e8dc14fbf`.
- CP-16C API middleware and tenant-aware render worker: `320f578349fdb489a74d93c6b045c8e33b5b239d`.
- CP-16C two-account API test: `40f4150aba11cb23b338c41a81e6c37078bdd264`.
- Backend test import correction: `d0b313145cbff954f215595217ff2d3490286c6e`.
- Beta branch CI trigger update: `f54f73c94e01b944a01f2617c0336d3615980cdb`.
