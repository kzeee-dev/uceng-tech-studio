# CP-16D — Media, Render, TTS, and Persistence Audit

**Status:** IMPLEMENTED BASELINE — AUTOMATED CI VERIFIED; EXTERNAL PROVIDER/STAGING VALIDATION PENDING  
**Branch:** `feature/public-beta-multiuser`

## Current implementation verified in code and CI

- Protected media, render, TTS, and Whisper routes require a server-verified Supabase identity through the account-isolation middleware.
- Media metadata is tenant-scoped. In PostgreSQL, forced row-level security policies enforce tenant ownership; in interim SQLite mode, each verified account selects a separate database file.
- Uploads are streamed to storage, capped at 100 MiB per request, restricted to an extension allowlist, and checked against file signatures. The detected MIME type is stored rather than trusting the browser's MIME header.
- Storage uses a provider-neutral `MediaStorage` interface with a local adapter for development and an S3-compatible adapter for private object operations. Production startup requires S3 configuration and rejects invalid custom endpoints or partial static credentials.
- Object keys are generated from the verified tenant UUID and a random object UUID. The key prefix is defense-in-depth only; authorization always starts from a tenant-scoped database row.
- Per-account media capacity is reserved transactionally before upload. PostgreSQL reservation uses a per-tenant advisory transaction lock to prevent concurrent quota oversubscription. Failed uploads release their reservations.
- Abandoned `uploading` reservations older than 24 hours are reconciled in bounded batches during authenticated tenant activity. Object deletion must succeed before the associated stale database row is removed.
- Render source, optional audio, output media, and TTS artifacts use the storage abstraction and tenant-scoped metadata.
- PostgreSQL render requests are persisted in a durable queue. A separate worker claims jobs with `FOR UPDATE SKIP LOCKED`, restores verified tenant context, renews leases, and supports stale-claim recovery/retries.
- Persistent per-tenant request budgets cover AI, Whisper, render, and TTS. Active render concurrency is capped per account.
- Production API and worker startup validate PostgreSQL TLS, storage configuration, and restricted non-owner/non-superuser runtime roles. The API and worker use separate database roles.

## Automated verification

The latest completed CI run is [run 48814245826](https://github.com/kzeee-dev/uceng-tech-studio/actions/runs/48814245826), on commit `1664d7e6c7f37ec9c4990053b64cb57314da7a80`. Frontend, backend, and package jobs all passed. The package job built the backend container, passed its non-root API smoke test, and uploaded the source artifact. The backend suite includes a regression test for checksum mismatch, legacy NULL checksums, missing database objects, and orphan bucket objects.

Automated CI and disposable PostgreSQL tests do not replace provider-backed staging validation. No real Supabase project, managed PostgreSQL instance, S3 bucket, or production worker deployment has been configured or tested.

## Remaining production blockers

1. Provision a managed PostgreSQL database with TLS and separate migration-owner, API-runtime, and worker-runtime roles. Apply migrations and grants using the deployment guide.
2. Provision a private S3-compatible bucket, credentials or workload identity, lifecycle controls, and provider-side backup/versioning.
3. Run the read-only bucket inventory/checksum audit with a dedicated cross-tenant audit identity. It compares object keys against tenant metadata, identifies missing/orphan objects, compares byte sizes, and streams object bytes to verify SHA-256 for rows that have a trusted digest. Do not infer tenant ownership from an object prefix alone. Any future deletion/reconciliation action must be separately approval-gated.
4. Deploy the API and the separate durable render worker on persistent, monitored infrastructure.
5. Run real Supabase registration/login and two-account isolation tests against staging, including media upload/download, render inputs/outputs, presets, publishing, and QA data.
6. Test worker restart/recovery, retries, concurrency, quota behavior, and cleanup in the deployed environment.
7. Configure backups and complete a restore drill for both PostgreSQL and object storage metadata/objects.
8. Add compute-time budgets, AI token/cost metering, distributed abuse controls, monitoring, and alerting.


## Read-only bucket inventory tool — implemented, not yet provider-verified

A read-only operational inventory command is available at `backend/scripts/media_storage_inventory.py`. Its PostgreSQL work is enclosed in an explicit `SET TRANSACTION READ ONLY` transaction before the first query, so database writes are rejected at the server. It requires a dedicated `MEDIA_AUDIT_DATABASE_URL` with approved cross-tenant read access plus the private bucket's read/list/get permissions. It compares every non-empty `media_assets.stored_name` against paginated bucket keys, reports missing database objects, orphan bucket objects, object-size mismatches, and SHA-256 mismatches for rows with a persisted digest, and writes a JSON report. It is intentionally read-only: it never deletes objects or database rows.

Run from the backend environment:

```bash
MEDIA_AUDIT_DATABASE_URL="$MEDIA_AUDIT_DATABASE_URL" S3_BUCKET="$S3_BUCKET" python scripts/media_storage_inventory.py
```

Optional settings: `S3_ENDPOINT_URL`, `S3_REGION`, paired `S3_ACCESS_KEY_ID`/`S3_SECRET_ACCESS_KEY`, and `MEDIA_AUDIT_REPORT`.

**Important limitations:** checksum verification is available only for rows with a non-NULL trusted upload-time SHA-256 value. Legacy rows remain explicitly unverified; they are counted in `checksum_unavailable_legacy_rows`, not treated as valid. The audit streams object bytes and does not trust ETags. The command has not been run against a real provider because no bucket or production credentials exist. Do not grant this audit identity to the API or worker. Do not delete orphan objects based on a single scan; require a second scan after a retention window and a separately approved deletion workflow.

## Security and migration rules

- Keep the object bucket private. Do not grant public ACLs or use public object URLs.
- Never accept a bucket key, tenant ID, or owner prefix from the browser as authorization. Resolve objects through an authenticated tenant-scoped database row.
- The API runtime role must not receive worker queue read/update/delete privileges. The worker uses its separate runtime role. Neither role may own application tables, bypass RLS, or perform schema DDL.
- Do not use migration-owner credentials in API or worker environments.
- Do not delete, rewrite, or migrate the existing local owner's SQLite database or media directory as part of deployment. Any migration requires a verified backup, explicit owner mapping, and a separate approval-gated checkpoint.
- Keep SQLite/local storage as a development/interim path. Do not describe it as suitable for horizontally scaled or ephemeral production hosting.

## Deployment references

- PostgreSQL roles, TLS, migrations, S3 configuration, Docker deployment, and backup/restore: `POSTGRESQL-DEPLOYMENT-GUIDE.md`.
- Supabase authentication setup: `SUPABASE-SETUP.md`.
- Database adapter and migration decisions: `DATABASE-ADAPTER-INVENTORY.md`, `ADR-001-DATABASE-PORTABILITY.md`, and `PRODUCTION-PERSISTENCE-ARCHITECTURE.md`.
