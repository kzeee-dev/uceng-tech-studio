# CP-16D-01 — Production Persistence Architecture Proposal

**Status:** IMPLEMENTATION BASELINE — PostgreSQL tenant RLS, private local/S3 storage adapters, durable render queue/worker, per-account media quota, and persistent API usage budgets are implemented and CI-tested; production provider selection and deployment remain pending  
**Branch:** `feature/public-beta-multiuser`  
**Baseline commit:** `c98904f074053a44288460c9ef90855dc778a6c6`  
**CI baseline:** run `48564716820` — frontend, backend, and package jobs PASS; backend suite 78 passed.

## 1. Purpose and non-negotiable safety rules

Define a migration path from the current single-instance SQLite/local-filesystem arrangement to production persistence for independent beta accounts.

- Keep all work on the beta feature branch.
- Do not modify, delete, rename, or bulk-migrate the existing local owner's SQLite database or media directory during the first implementation stages.
- Do not expose Supabase service-role credentials, storage credentials, or Gemini credentials to browser code.
- Do not make user media objects public.
- Never authorize object access using a browser-supplied owner UUID, bucket key, or storage path.
- Keep the current SQLite implementation available as the development/interim mode until the production path has passed isolated tests.

## 2. Verified baseline

The current `backend/app/database.py` selects either the configured default SQLite file or a per-verified-user SQLite file under `tenants/<uuid>.db`. It exposes a raw SQLite connection context manager and creates the application tables directly with SQLite DDL.

The configuration now supports optional `DATABASE_URL`, and the backend pins SQLAlchemy Core, Alembic, and psycopg 3. SQLite remains the default local mode. The PostgreSQL engine is provider-neutral and uses a transaction-local verified tenant context. No managed database provider, object-storage provider, or production credentials have been selected or configured.

The media audit records that media binaries are held in one shared local directory, while metadata is tenant-scoped. Render work is an in-process FastAPI background task. These are interim behaviors, not production durability guarantees.

## 3. Target architecture

### 3.1 Database

Target: managed PostgreSQL with:
- A single shared relational database.
- Explicit `user_id` ownership columns on every tenant-owned row.
- Database indexes beginning with or including `user_id` for tenant access patterns.
- Foreign keys that include tenant ownership where practical, preventing cross-tenant parent/child references.
- Versioned, ordered schema migrations with a recorded migration version.
- Transactions around multi-row state changes.
- No request-supplied tenant selector. The authenticated server-side Supabase subject remains the sole source of the tenant UUID.

#### Implemented PostgreSQL tenant-RLS foundation

- Alembic revision `0002_postgres_tenant_rls` adds `user_id UUID NOT NULL` to all 15 application tables, with a default derived from the transaction-local tenant setting.
- Every tenant table has forced Row-Level Security (`ENABLE` + `FORCE`) and a `USING` / `WITH CHECK` policy comparing `user_id` to `nullif(current_setting('app.current_user_id', true), '')::uuid`.
- The application connection sets that value with `set_config(..., true)` inside each SQLAlchemy transaction. It resets automatically at transaction end; no tenant context means no visible rows and inserts fail closed.
- Parent/child references use composite `(user_id, id)` constraints. The `channel_identity` singleton is now keyed by `(user_id, id)`.
- The application DB role must be `NOSUPERUSER NOBYPASSRLS` and must not own tenant tables. Use a separate migration owner for Alembic.
- Revision `0002` refuses to run if any application table is non-empty. This is intentional: owner data requires a separate, explicit, backup-verified migration process.
- CI uses an ephemeral PostgreSQL 16 service to test schema upgrade/rollback, RLS policy flags, non-bypass role, account isolation, composite FK rejection, and API/background-render paths. This is not a production provider or deployment.

Do not simply point the current raw SQLite connection code at PostgreSQL. The current implementation uses SQLite-specific connection setup, row factories, DDL, and likely positional placeholder assumptions. First introduce and test a database access boundary, inventory all SQL call sites and SQLite-specific behavior, then migrate modules incrementally.

The database decision is recorded in `ADR-001-DATABASE-PORTABILITY.md`: SQLAlchemy 2.x Core plus Alembic. All SQL callsites in `main.py`, `style_engine.py`, and `production_qa.py` now use named binds, mapping results, and generated IDs via `RETURNING`. The SQLite compatibility path remains active by default.

### 3.2 Object storage

Target: private S3-compatible object storage behind a backend-owned storage interface.

Required interface operations:
- put/upload a stream to a server-generated object key;
- open/read an object for an authorized download;
- delete an object after a verified metadata lookup;
- inspect object metadata (size, checksum, content type);
- create a short-lived signed download URL only after authorization, if the selected provider supports it.

Object key format: `<verified-user-uuid>/<random-object-uuid>`. The prefix is defense-in-depth, not the authorization mechanism. Every operation must first resolve a media row in the authenticated user's database scope.

A provider-neutral S3-compatible adapter is implemented, alongside the local adapter. Upload, download, render input/output, and TTS now pass through the storage interface; downloads are streamed through the authenticated backend and no public ACL or public URL is created. Provider remains unselected and unconfigured. Compare region/data residency, pricing, private bucket controls, lifecycle rules, SDK compatibility, and backup/export capability before committing to a vendor.

### 3.3 Media metadata

The media row stores at minimum:
- stable application media ID;
- authenticated owner UUID;
- provider/storage namespace and object key;
- original display filename (metadata only);
- validated media category and detected MIME type;
- byte size and nullable SHA-256 digest (`sha256`);
- upload/inspection status;
- created timestamp and optional retention/deletion state.

Migration `0007_media_sha256` adds the nullable digest without fabricating values for legacy rows. New standard uploads, TTS artifacts, and rendered video outputs compute SHA-256 from server-side file bytes before storage and persist it with the media reservation. The read-only S3 inventory streams object bytes and compares the digest; it never relies on ETag. Legacy rows with NULL remain explicitly unverified.

Do not trust the client MIME type or filename as proof of content. Validate file signature and inspect media metadata before marking an asset ready. Use a temporary/quarantine state until inspection succeeds.

### 3.4 Render jobs

Do not treat FastAPI in-process `BackgroundTasks` as a durable production queue. Persist a render job state machine and enqueue work to a durable worker system only after the database transaction commits.

Minimum states: `queued`, `processing`, `succeeded`, `failed`, `cancelled`. Store attempt count, timestamps, bounded error details, owner UUID, source/output media IDs, and an idempotency key. Workers must claim jobs atomically, enforce per-user/global concurrency, and recover stale processing jobs after restart. Output objects must be private and registered in the owner's metadata scope.

A durable PostgreSQL `render_queue` table and separate `python -m app.render_worker` process are implemented. The worker claims with `FOR UPDATE SKIP LOCKED`, restores tenant context, renews a lease during long renders, and reclaims stale claims after restart. SQLite development mode retains local in-process tasks. The worker has not been deployed or supervised in staging; provider/hosting and operational verification remain pending.

## 4. Safe migration sequence

1. Inventory every database call site, SQL dialect dependency, transaction boundary, and table relationship. — COMPLETE
2. Add automated schema snapshot/migration tests while retaining SQLite as the baseline. — COMPLETE
3. Introduce a database adapter/contract and prove existing tests against SQLite without behavior changes. — COMPLETE
4. Add PostgreSQL schema migrations and a dedicated disposable test database. Do not point tests at user data. — RLS foundation implemented; disposable CI test active.
5. Add tenant ownership columns and constraints; test cross-tenant reads, writes, joins, foreign keys, and background jobs. — Core paths verified; expand full API matrix.
6. Add private object storage adapter with a local fake/test implementation and provider integration tests. — Provider-neutral local/S3 adapter and fake-client tests implemented; real provider integration pending.
7. Route new uploads to private object storage; validate content, compute and persist upload-time SHA-256, then complete the media metadata state. — Implemented and CI-verified; real-provider readback audit pending.
8. Add authorized download and deletion flows; test guessed IDs and cross-tenant IDs.
9. Add durable PostgreSQL render queue, separate worker, lease renewal, and stale-claim recovery. — Implemented and exercised in disposable PostgreSQL API integration tests; staging restart/retry/idempotency drill pending.
10. Only after staging verification, design an explicit owner-data migration utility. It must copy, not destructively move; verify row counts, file counts, byte sizes, checksums, and owner mapping; provide rollback; and require a verified backup plus explicit owner approval.

## 5. Required test matrix

- PostgreSQL migrations apply from an empty database and upgrade from the previous schema.
- Two tenants cannot select, update, delete, join, download, or render one another's records.
- Tenant-owned foreign keys reject cross-tenant references.
- Upload validation rejects mismatched extension/signature, malformed media, oversize files, and spoofed MIME types.
- Interrupted uploads and metadata failures leave recoverable temporary objects and are reconciled.
- Signed URLs expire and cannot be issued for another tenant's object.
- Worker restart recovers stale jobs; retries are bounded and idempotent.
- Per-user storage, upload, AI, Whisper, and render limits are enforced server-side.
- Backup restore reproduces database metadata and object access; perform a documented restore drill.
- Existing local SQLite and media fixtures remain byte-for-byte unchanged throughout migration tests.

## 6. Decisions intentionally deferred

No cloud provider, region, bucket, database vendor, queue vendor, hosting platform, or pricing plan is selected here. Do not request or commit secrets in GitHub. Provider selection is a decision gate before integration work, not a reason to block provider-neutral interfaces and test doubles.

## 7. Exit criteria for this design checkpoint

- SQL call-site inventory and database contract are documented.
- Provider comparison and decision record exist before provider-specific implementation.
- Migration and rollback plan is reviewed.
- Existing SQLite mode remains green in CI.
- No user data is moved or deleted.
