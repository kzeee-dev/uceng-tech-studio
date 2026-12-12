# CP-16E — Staging deployment preflight checklist

**Status:** PREPARATION ONLY — no provider provisioned, no deployment performed  
**Branch:** `feature/public-beta-multiuser`  
**Purpose:** Convert the remaining external deployment work into a safe, ordered checklist. This document does not select a vendor or authorize spending, data migration, or production deployment.

## 1. Current verified boundary

- CI run [48814245826](https://github.com/kzeee-dev/uceng-tech-studio/actions/runs/48814245826) passed frontend, backend, package, Docker image build, non-root API smoke test, and artifact upload.
- Disposable PostgreSQL CI verifies migrations, forced RLS, tenant isolation, role restrictions, render queue behavior, and API integration paths.
- S3 adapter and read-only bucket inventory/checksum audit are implemented and unit-tested.
- No real Supabase project, managed PostgreSQL database, private object bucket, staging hostname, or deployed render worker has been configured.
- Therefore this is not a staging deployment and does not establish public-beta readiness.

## 2. Decisions required before provisioning

Record decisions in a reviewed deployment decision record before creating paid resources:

| Decision | Required evidence |
|---|---|
| Hosting/API region | Indonesia-user latency, supported persistent services, HTTPS, logs, outbound access, monthly cost |
| PostgreSQL provider/plan | PostgreSQL 16+, TLS, automated backups/PITR, restore/export access, separate roles, connection limits |
| Object storage | Private S3-compatible API, region, lifecycle/versioning, egress and request pricing, backup/export |
| Worker hosting | Long-running process supervision, restart policy, CPU/RAM limits, persistent logs, separate credentials |
| Supabase Auth | Project region, email verification/recovery configuration, allowed redirect URLs, rate limits |
| Public hostname | HTTPS certificate, exact origin for CORS, DNS control |

Do not provision a resource until its monthly recurring cost and any usage/egress charges are understood and approved. Prefer free tiers only when their sleep, storage, bandwidth, retention, and connection limits are compatible with a reliable beta; never treat a free tier as durable by assumption.

## 3. Secret and identity handling

Create separate credentials for:
- migration owner (deployment migration step only);
- API database runtime role;
- render-worker database runtime role;
- read-only cross-tenant media audit identity;
- private object storage access;
- Supabase browser publishable/anon key and server-side auth configuration;
- backend AI provider key.

Rules:
- Put secrets only in the provider's encrypted secret manager or protected deployment environment.
- Never paste passwords, database URLs, service-role keys, storage secrets, or AI keys into chat, issue text, logs, or Git.
- Never use the migration-owner or audit identity in the API or worker.
- Never grant API/worker superuser, table ownership, schema CREATE, or RLS bypass.
- Keep the object bucket private; browser requests must not choose owner UUIDs or object keys as authorization.

## 4. Ordered staging procedure

1. Approve provider/region/cost decisions and create an isolated staging environment.
2. Create a new empty PostgreSQL database. Do not point migrations at the owner's SQLite database or any populated application database.
3. Create migration-owner, API-runtime, and worker-runtime roles. Apply Alembic migrations with the migration-owner URL only in a one-shot protected deployment step.
4. Apply and verify the API/worker queue privilege split from `POSTGRESQL-DEPLOYMENT-GUIDE.md`; verify runtime roles are non-superuser, NOBYPASSRLS, non-owner, and lack schema CREATE.
5. Create a private S3 bucket. Configure lifecycle/versioning and a separate audit identity with only the cross-tenant database read plus bucket list/get permissions needed by the inventory command.
6. Deploy the API and worker as separate services with independent secrets, HTTPS, health checks, bounded resources, safe logs, and restart supervision.
7. Configure Supabase Auth email verification, recovery, redirect URLs, and the exact HTTPS CORS origin. Confirm browser code contains only the public publishable/anon key.
8. Run the read-only media inventory. Save the JSON report, investigate every missing/orphan/size/checksum finding, and do not delete anything as part of the audit.
9. Execute two-account E2E: registration, verification, login, refresh, logout, recovery; CRUD isolation; scripts/research/presets/Muse plans/QA; media upload/download; render queue/output; quotas and rate limits.
10. Restart API and worker during queued/processing work. Verify lease recovery, bounded retries, idempotency, concurrency caps, and private output ownership.
11. Configure database and object backups. Restore into a separate isolated recovery environment and verify row counts, tenant policies, object inventory, checksums, and authorized downloads.
12. Review logs, alerts, abuse limits, AI cost controls, retention, support and incident response. Only then request a separate beta release approval.

## 5. Release gate — all must pass

- [ ] Provider and recurring/variable costs explicitly approved.
- [ ] Staging database is new, empty, TLS-enabled, migrated, and role-verified.
- [ ] API and worker use separate restricted database roles.
- [ ] Private object storage is configured and read-only inventory has no unexplained findings.
- [ ] Supabase registration, email verification, recovery, refresh, and logout pass against staging.
- [ ] Two independent accounts cannot read, mutate, download, or render one another's data.
- [ ] Worker restart/retry/concurrency and quota tests pass in deployed staging.
- [ ] Backup and isolated restore drill pass for database and object storage.
- [ ] HTTPS, exact CORS, secrets, safe logs, health checks, monitoring, and alerts are verified.
- [ ] Existing owner SQLite database/media remain untouched unless a separate approved migration checkpoint exists.
- [ ] A separate explicit approval is recorded before inviting external beta testers.

## 6. Explicit non-goals of this preflight

This checklist does not create accounts, choose providers, provision paid services, deploy code, migrate owner data, delete media, or invite testers. Those actions require provider decisions, protected credentials, and their own verification checkpoints.
