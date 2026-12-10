# CP-16 — Public Beta Multi-User Readiness

**Status:** CP-16A COMPLETE; CP-16B IMPLEMENTED; CP-16C SINGLE-INSTANCE ISOLATION IMPLEMENTED AND CI VERIFIED (80 backend tests, frontend build, package job PASS); CP-16D DESIGN BASELINE COMPLETE (ADR-001 accepted for implementation planning); ADAPTER IMPLEMENTATION NOT STARTED; CP-16E NOT STARTED.  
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
- Media binaries currently remain in a shared local media directory. Media metadata and lookups are resolved through the requesting account's isolated database, and stored filenames are generated UUIDs. This is an interim single-instance arrangement; it has no per-user storage quota and is not durable object storage.
- Background render jobs explicitly re-enter the originating account's database context before reading or writing records.
- Added tests for unique tenant database paths and cross-account script isolation.

### Important boundary

This is an interim **single-instance SQLite isolation model**, not the final production data architecture. It requires a persistent local volume and a single application instance. It is not suitable for horizontally scaled or ephemeral hosting. PostgreSQL and durable object storage remain required for production rollout.

## Verification status — AUTOMATED CI PASS; REAL SUPABASE E2E PENDING

- Latest complete CI run `48567929454` on commit `204befe400444620c66fcdf04ba2e366097b9c2d`: backend, frontend, and clean source package jobs all PASS. The preceding code-test run `48567780381` on commit `fec8ec4dcfbb704ef5a3a0c71d4d195b6ba33e69` reports `80 passed, 3 warnings`; frontend and package jobs also PASS. [Latest complete run](https://github.com/kzeee-dev/uceng-tech-studio/actions/runs/48567929454).
- Production CORS allowlist is now environment-configurable with `CORS_ALLOWED_ORIGINS`; localhost remains the development default. The exact deployed origin still needs configuration and verification.
- No real Supabase project credentials have been configured or tested.
- No real two-account end-to-end test has been performed.

Do not announce the app as public-beta ready or invite testers until backend tests, frontend build, real Supabase registration/login, and two-account tests pass.

## CP-16D — Production persistence and operations — IN PROGRESS

- Completed initial media/render/TTS path audit; see `MEDIA-STORAGE-AUDIT.md`. Media files are stored locally under one shared root; DB lookup is tenant-scoped, but physical storage is not durable. Upload/TTS writes have no per-user aggregate quota, and rendering is an in-process background task. Production must move to private object storage and a durable queue.
- Added environment-configurable exact CORS origins; see `CORS_ALLOWED_ORIGINS` in `backend/.env.example`. Wildcard origins are rejected.
- Added the production persistence architecture proposal at `PRODUCTION-PERSISTENCE-ARCHITECTURE.md`, the database adapter/SQL call-site inventory at `DATABASE-ADAPTER-INVENTORY.md`, and accepted `ADR-001-DATABASE-PORTABILITY.md`. The ADR selects SQLAlchemy 2.x Core + Alembic for implementation planning, retaining SQLite during transition and requiring disposable PostgreSQL integration tests. These remain design/audit documents only; no provider integration, dependency change, schema change, or user-data migration has begun.
- Added an API regression test proving account B cannot list or download account A's uploaded media and cannot see account A's publishing item. Backend CI reports `80 passed, 3 warnings` on commit `fec8ec4dcfbb704ef5a3a0c71d4d195b6ba33e69`. A second regression test verifies that the background render worker restores account A's tenant context and that account B cannot read its render job or output metadata.
- Latest CORS hardening and regression test commits: `59f1862a538c8a9602b8780953a830261b91523a`, `c98904f074053a44288460c9ef90855dc778a6c6`.


- Inventory all SQL call sites and SQLite-specific assumptions; define and test the database adapter contract.
- Select PostgreSQL migration framework and provider only after the inventory and provider comparison.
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

## Latest changes

- Media/render/TTS production-readiness audit: `ad1ec39bfb405ab8f70fd8976b75f0641a371981`.
- Production persistence architecture proposal: `45dad189b1de5b2777c70c25fd290926e9d071d3`.
- Database adapter and SQL call-site inventory: `dc2c3bf2aa53cf8d1ca8426ade9693515b139548`.
- Cross-account media and publishing isolation regression test: `8272ebcd62694ccc6facdac2de40ac9df21302f0`.
- Background render tenant-context isolation regression test: `fec8ec4dcfbb704ef5a3a0c71d4d195b6ba33e69`.
- Database portability decision (SQLAlchemy Core + Alembic): `dddfcd10f8c64f55e22778f3124eb3097f3d9f05`.

- CORS environment configuration: `e21a93215bc6d1218540884d3f4c87f1124cfa99`, `e370f695c25a6fc4fd9eb436a7e498e8a7f4e585`, `322239f72b93c545d22b5a69cf78281bae783168` (CI verification in progress at time of this note).
