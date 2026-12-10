# PostgreSQL deployment and role-safety guide

**Status:** IMPLEMENTATION GUIDE — NOT DEPLOYED  
**Branch:** `feature/public-beta-multiuser`  
**Related:** `ADR-001-DATABASE-PORTABILITY.md`, `PRODUCTION-PERSISTENCE-ARCHITECTURE.md`

## 1. Current implementation boundary

The repository now has a provider-neutral PostgreSQL connection mode, SQLAlchemy Core access, Alembic migrations, tenant ownership columns, composite tenant-aware foreign keys, and forced Row-Level Security (RLS) for all 15 application tables.

The CI workflow verifies this against a disposable PostgreSQL 16 service. It does not create a production database, select a cloud provider, or migrate the owner's SQLite data.

SQLite remains the default when `DATABASE_URL` is blank.

## 2. Required database roles

Use separate credentials for schema migration and application traffic.

### Migration owner

- Owns the application schema and tables.
- Can create/alter tables, indexes, constraints, policies, and Alembic's version table.
- Is used only by a controlled deployment migration step.
- Is never exposed to the running application or browser.

### Application role

- Must be `NOSUPERUSER`, `NOBYPASSRLS`, and must not own tenant tables.
- Receives only `USAGE` on the application schema, `SELECT/INSERT/UPDATE/DELETE` on application tables, and the required sequence privileges.
- Must not receive schema ownership, DDL privileges, role-management privileges, or RLS bypass.
- Is used only by the backend through `DATABASE_URL`.

Do not run the application as the PostgreSQL superuser, migration owner, table owner, or a role with `BYPASSRLS`. `FORCE ROW LEVEL SECURITY` does not constrain superusers or roles with RLS bypass.

## 3. Migration procedure for a new empty database

1. Provision a PostgreSQL 16+ database in the selected provider and region. Provider selection remains a separate decision.
2. Configure TLS and create the separate migration-owner and application roles.
3. Set the migration connection URL only in the protected deployment environment.
4. Run `alembic upgrade head` from the `backend/` directory using the migration-owner URL.
5. Verify Alembic revision `0002_postgres_tenant_rls`, all 15 tenant tables, composite foreign keys, and forced RLS policies.
6. Grant the application role the minimal schema/table/sequence privileges described above.
7. Set the backend's `DATABASE_URL` to a `postgresql+psycopg://` URL for the application role.
8. Configure Supabase Auth and exact production CORS origins separately; then perform the real registration/login and two-account staging tests.

Revision `0002_postgres_tenant_rls` intentionally refuses to run if any application table is non-empty. It is for a new empty schema. Existing SQLite or populated PostgreSQL data requires a separate reviewed migration process.

## 4. Tenant enforcement behavior

- The tenant UUID is derived only from the verified Supabase bearer token.
- The backend sets `app.current_user_id` with transaction-local `set_config(..., true)` on each PostgreSQL transaction.
- RLS policies use `nullif(current_setting('app.current_user_id', true), '')::uuid`. An absent/empty context matches no tenant and inserts fail due to the non-null ownership column.
- Every tenant table has forced RLS. Parent/child relationships use composite keys including `user_id`.
- The `channel_identity` singleton is keyed by `(user_id, id)`, allowing one identity per tenant.
- The browser must never supply a tenant UUID, schema name, or owner selector.

## 5. Rollback and owner-data safety

- Do not downgrade a populated tenant-RLS schema. The migration's downgrade intentionally refuses to remove tenant ownership when any application table contains rows.
- Recovery for a deployed database must use a verified provider backup or point-in-time restore, not an improvised schema downgrade.
- Do not point Alembic at the owner's existing local SQLite file during CI or development.
- Do not import the owner's local SQLite database or media until there is a verified backup, explicit owner-to-auth-UUID mapping, row/checksum verification, and explicit approval.

## 6. Remaining release gates

This guide does not make the product public-beta ready. Still required:

- Select and configure an actual managed PostgreSQL provider and run the full staging smoke suite.
- Real Supabase registration, email verification, login, refresh, logout, and two-account API E2E.
- Move media binaries to private durable object storage; current local shared media storage is interim.
- Replace in-process render `BackgroundTasks` with a durable queue and worker recovery.
- Add per-user storage, upload, AI, Whisper, render, and concurrency quotas/rate limits.
- Configure backups and complete a restore drill.
- Configure HTTPS, production CORS, secret management, observability, and safe logs.

Never paste database URLs, passwords, Supabase secrets, storage keys, or Gemini keys into chat or commit them to Git.
