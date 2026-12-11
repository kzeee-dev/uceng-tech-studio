# PostgreSQL deployment and role-safety guide

**Status:** IMPLEMENTATION GUIDE — NOT DEPLOYED  
**Branch:** `feature/public-beta-multiuser`  
**Related:** `ADR-001-DATABASE-PORTABILITY.md`, `PRODUCTION-PERSISTENCE-ARCHITECTURE.md`

## 1. Current implementation boundary

The repository now has a provider-neutral PostgreSQL connection mode, SQLAlchemy Core access, Alembic migrations, tenant ownership columns, composite tenant-aware foreign keys, forced Row-Level Security (RLS) for all 15 tenant data tables plus the operational `api_rate_limits` table, a private local/S3-compatible storage adapter, a PostgreSQL-backed render queue/worker, per-account media quotas, and persistent minute/day usage budgets for AI, Whisper, TTS, and rendering.

The CI workflow verifies this against a disposable PostgreSQL 16 service. It does not create a production database, select a cloud provider, or migrate the owner's SQLite data.

SQLite remains the default when `DATABASE_URL` is blank.

## 2. Required database roles

Use separate credentials for schema migration and application traffic.

### Migration owner

- Owns the application schema and tables.
- Can create/alter tables, indexes, constraints, policies, and Alembic's version table.
- Is used only by a controlled deployment migration step.
- Is never exposed to the running application or browser.

### API role

- Must be `NOSUPERUSER`, `NOBYPASSRLS`, and must not own tenant tables.
- Receives `USAGE` on the application schema, CRUD privileges on tenant data and `api_rate_limits`, and required sequence privileges.
- Receives **INSERT only** on `render_queue`; it cannot inspect or modify the cross-tenant worker queue.
- Is used only by the API service through its `DATABASE_URL`.

### Render worker role

- Is a separate `NOSUPERUSER`, `NOBYPASSRLS`, non-owner login used only by the supervised worker service.
- Receives CRUD privileges on tenant data tables under the same forced RLS policies, plus `SELECT/UPDATE/DELETE` on the internal `render_queue`.
- Does not need `INSERT` on `render_queue`; the API inserts jobs and the worker claims/completes them.
- Uses its own `DATABASE_URL` in the worker service; never share the worker URL with the API container.

After migrations, an operator can apply the queue privilege split (substitute the actual role names):

```sql
REVOKE SELECT, UPDATE, DELETE ON TABLE render_queue FROM uceng_api;
GRANT INSERT ON TABLE render_queue TO uceng_api;
GRANT SELECT, UPDATE, DELETE ON TABLE render_queue TO uceng_worker;
```

Keep both runtime roles non-owner and without RLS bypass. Do not run either service as the PostgreSQL superuser, migration owner, table owner, or a role with `BYPASSRLS`. `FORCE ROW LEVEL SECURITY` does not constrain superusers or roles with RLS bypass.

## 3. Migration procedure for a new empty database

1. Provision a PostgreSQL 16+ database in the selected provider and region. Provider selection remains a separate decision.
2. Configure TLS and create separate migration-owner, API, and render-worker roles.
3. Set `MIGRATION_DATABASE_URL` only in the protected deployment migration step, pointing to the migration-owner URL. The Alembic environment explicitly prefers this variable, then `DATABASE_URL`, then the local config default.
4. Run `alembic upgrade head` from the `backend/` directory using the migration-owner URL.
5. Verify Alembic revisions `0002_postgres_tenant_rls` through `0006_api_rate_limits`, all 15 tenant data tables, the RLS-protected operational rate-limit table, composite foreign keys, forced RLS policies, and the internal render queue.
6. Grant the API role CRUD on tenant tables and `api_rate_limits`, plus INSERT only on `render_queue`. Grant the worker role CRUD on tenant tables and SELECT/UPDATE/DELETE on `render_queue`; apply the SQL privilege split above.
7. Set the backend's `DATABASE_URL` to a `postgresql+psycopg://` URL for the non-owner application role with `?sslmode=require` (or stronger), set `APP_ENV=production`, and configure Supabase, S3, and exact HTTPS CORS origins. Production startup fails closed if SQLite/local media, missing auth config, insecure CORS, or a migration-owner URL is present.
8. Run the separate worker process with the dedicated worker-role URL and `APP_ENV=production`: `python -m app.render_worker` from `backend/`. The worker validates PostgreSQL TLS and S3 settings independently, without requiring the API's Supabase/CORS secrets. Keep it supervised as a long-running service; PostgreSQL mode no longer relies on FastAPI in-process `BackgroundTasks` for render jobs.
9. Configure private S3-compatible storage with `MEDIA_STORAGE_BACKEND=s3`, a private `S3_BUCKET`, endpoint/region, and credentials or workload identity. Keep the bucket private and do not grant public object access.
10. Configure Supabase Auth and exact production CORS origins separately; then perform the real registration/login and two-account staging tests.

Revision `0002_postgres_tenant_rls` intentionally refuses to run if any application table is non-empty. It is for a new empty schema. Existing SQLite or populated PostgreSQL data requires a separate reviewed migration process.

## 3.1 Container deployment

`backend/Dockerfile` builds one non-root Python 3.11 image containing the API, Alembic migrations, FFmpeg, and the render worker module. The CI package job builds this image to catch Dockerfile regressions.

- Migration one-shot command: `alembic upgrade head` with `MIGRATION_DATABASE_URL` set to the migration-owner URL.
- API service command (default): the image honors the platform `PORT` variable and starts `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers`.
- Worker service command: `python -m app.render_worker` with the separate render-worker-role `DATABASE_URL` and `APP_ENV=production`. The worker has its own startup guard for PostgreSQL TLS and S3; it does not need Supabase browser-auth or CORS settings.
- Do not pass `MIGRATION_DATABASE_URL` to the long-running API or worker services.
- Configure the platform health check to call `GET /api/health`. Deploy the frontend separately as a static site and set its exact HTTPS origin in backend CORS and Supabase redirect allowlists.
- The image excludes `.env` files, local databases, media data, caches, and tests. Supply all secrets through the host's secret manager, never as image build arguments. Production startup requires PostgreSQL `sslmode=require` (or stronger) and rejects a custom S3 endpoint that is not HTTPS.

## 4. Media storage and durable render processing

- `MEDIA_STORAGE_BACKEND=local` keeps private local files for development. `MEDIA_STORAGE_BACKEND=s3` selects the S3-compatible adapter. The database row remains the authorization source; a UUID owner prefix is only defense-in-depth.
- Uploads and downloads go through the storage adapter. Downloads are streamed through the authenticated backend; the app does not create public URLs or set public ACLs.
- PostgreSQL render requests insert both `render_jobs` and `render_queue` rows in one transaction. The queue table is internal worker metadata and is not exposed through API routes.
- The worker claims jobs with `FOR UPDATE SKIP LOCKED`, restores the tenant context, renews its lease during long renders, and recovers stale claims after a process restart. SQLite development mode retains its local in-process task path.
- Run and supervise at least one worker process for PostgreSQL mode. If the worker is stopped, render jobs remain durably queued rather than silently disappearing.
- Per-tenant minute/day counters are persisted in `api_rate_limits` under forced RLS. Default budgets: AI 8/min and 60/day; Whisper 2/min and 20/day; render 2/min and 20/day with at most 2 queued/processing jobs per account; TTS 4/min and 40/day. Configure the concurrency ceiling with `RENDER_CONCURRENT_JOBS_PER_USER`. Configure through the matching `*_REQUESTS_PER_MINUTE` and `*_REQUESTS_PER_DAY` environment variables. These are request budgets, not a billing meter or distributed concurrency semaphore.

## 5. Tenant enforcement behavior

- The tenant UUID is derived only from the verified Supabase bearer token.
- The backend sets `app.current_user_id` with transaction-local `set_config(..., true)` on each PostgreSQL transaction.
- RLS policies use `nullif(current_setting('app.current_user_id', true), '')::uuid`. An absent/empty context matches no tenant and inserts fail due to the non-null ownership column.
- Every tenant table has forced RLS. Parent/child relationships use composite keys including `user_id`.
- The `channel_identity` singleton is keyed by `(user_id, id)`, allowing one identity per tenant.
- The browser must never supply a tenant UUID, schema name, or owner selector.

## 6. Rollback and owner-data safety

- Do not downgrade a populated tenant-RLS schema. The migration's downgrade intentionally refuses to remove tenant ownership when any application table contains rows.
- Recovery for a deployed database must use a verified provider backup or point-in-time restore, not an improvised schema downgrade.
- Do not point Alembic at the owner's existing local SQLite file during CI or development.
- Do not import the owner's local SQLite database or media until there is a verified backup, explicit owner-to-auth-UUID mapping, row/checksum verification, and explicit approval.

## 6.1 Backup and restore drill

Before inviting beta users, configure provider-managed encrypted backups/PITR for PostgreSQL and versioning or a separate encrypted backup policy for the private object bucket. Keep backup credentials outside the API container.

For logical `pg_dump`, the backup identity must have visibility to every tenant row. Because `FORCE ROW LEVEL SECURITY` also constrains table owners, a normal application role or migration owner may not produce a complete multi-tenant dump. Prefer provider-managed backups/PITR; otherwise use a dedicated backup-only privileged identity (with the provider-required RLS bypass) solely in the protected backup workflow. Never grant that privilege to the API or render-worker role.

Example database backup using a protected operator environment:

```sh
umask 077
pg_dump --format=custom --no-owner --no-acl --file "$BACKUP_FILE" "$BACKUP_DATABASE_URL"
pg_restore --list "$BACKUP_FILE" > "$BACKUP_FILE.contents.txt"
```

Restore only into a new isolated recovery/staging database; do not restore over production during a drill:

```sh
createdb --maintenance-db="$RESTORE_ADMIN_DATABASE_URL" "$RESTORE_DATABASE_NAME"
pg_restore --exit-on-error --no-owner --no-acl --dbname "$RESTORE_DATABASE_URL" "$BACKUP_FILE"
```

After restore, reapply the separate application-role grants, confirm `alembic current`, verify all tenant tables and forced-RLS policies, and run the two-account smoke suite. Restore matching media objects into a private recovery bucket, then verify media metadata, object existence, download authorization, and representative render inputs/outputs. Record backup timestamp, object inventory/checksums, restore duration, and any missing rows/files. A backup is not considered verified until the application-level checks pass.

Never run the restore commands against the production database during a drill. Store the dump and object backup in encrypted, access-controlled locations and verify that restore credentials are distinct from runtime app credentials.

## 7. Remaining release gates

This guide does not make the product public-beta ready. Still required:

- Select and configure an actual managed PostgreSQL provider and run the full staging smoke suite.
- Real Supabase registration, email verification, login, refresh, logout, and two-account API E2E.
- Select and configure the actual S3-compatible object storage provider, bucket, region, lifecycle, and backup policy; the adapter exists but no provider is configured.
- Deploy and supervise the durable render worker in staging; verify restart recovery, worker concurrency, failure retries, and orphan-output cleanup.
- Media storage quota is enforced per verified tenant before upload reservation; uploads are capped at 100 MiB and validate file signatures before private storage. Standard uploads, TTS output, and rendered video output persist a server-computed SHA-256 digest in `media_assets.sha256` (migration `0007_media_sha256`). Stale `uploading` reservations and their objects older than 24 hours are reconciled in the active tenant scope on authenticated API activity. The read-only bucket inventory tool now checks missing/orphan objects, sizes, and SHA-256 for rows with a digest; running it against the selected real provider and handling any findings remain staging work. Legacy rows with NULL digests are reported as unverified.
- Minute/day request budgets are implemented and persist across backend instances in PostgreSQL. Still add render compute-time budgets, concurrent-render caps, AI token/cost metering, abuse monitoring, and operational alerts; request counts are not a substitute for resource accounting.
- Configure backups and complete a restore drill.
- Configure HTTPS, production CORS, secret management, observability, and safe logs.

Never paste database URLs, passwords, Supabase secrets, storage keys, or Gemini keys into chat or commit them to Git.
