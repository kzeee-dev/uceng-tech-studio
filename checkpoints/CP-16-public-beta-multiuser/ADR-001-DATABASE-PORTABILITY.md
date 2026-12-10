# ADR-001 — Database portability and migration strategy

**Status:** ACCEPTED; D1 AND D2 IMPLEMENTED; POSTGRESQL RLS FOUNDATION AND CORE API INTEGRATION VERIFIED IN CI; PROVIDER/STAGING GATES PENDING  
**Date:** 2026-12-10  
**Branch:** `feature/public-beta-multiuser`  
**Scope:** CP-16D database adapter and PostgreSQL migration

## Decision

Adopt **SQLAlchemy 2.x Core with Alembic** as the single database access and schema-migration foundation.

- Use synchronous SQLAlchemy Core connections and explicit transactions. This matches the current synchronous FastAPI route handlers and render worker; async database I/O is not required for this migration.
- Keep SQL expressed with SQLAlchemy Core statements or `text()` using named parameters. Do not preserve SQLite qmark placeholders as an application contract.
- Return rows through SQLAlchemy `RowMapping` / `Result.mappings()`; application code must not depend on `sqlite3.Row`.
- Retrieve generated identifiers through portable `RETURNING` statements where supported by the selected SQLite and PostgreSQL versions. Do not depend on DB-API `cursor.lastrowid`.
- Put schema evolution in ordered Alembic revisions. Production startup must not create or mutate the production schema implicitly.
- Keep SQLite as the local-development and regression-test backend during the transition. PostgreSQL becomes the production shared-database backend only after the migration and integration gates pass.
- Do not introduce ORM models as a second persistence style. Core tables/expressions plus explicit repository helpers are sufficient for the current application.

## Why this choice

The audited application has three SQL-heavy modules (`main.py`, `style_engine.py`, and `production_qa.py`) plus SQLite DDL in `database.py`. The current contract relies on qmark placeholders, `sqlite3.Row`, `cursor.lastrowid`, SQLite DDL, and SQLite-specific `ON CONFLICT` behavior. A thin qmark-translating DB-API wrapper would preserve those hidden assumptions and create a custom portability layer to maintain.

SQLAlchemy Core supplies tested SQLite and PostgreSQL dialect handling, transaction boundaries, named binds, row mappings, and generated-value retrieval. Alembic supplies ordered, reviewable schema changes and supports a staged SQLite-to-PostgreSQL path. This is a deliberate call-site migration, not a DSN-only switch.

## Target runtime configuration

- `DATABASE_URL` selects the backend. Secrets are supplied only through deployment secret configuration; never commit credentials.
- Local SQLite configuration remains supported for development and existing local workspaces.
- PostgreSQL production mode uses one shared database and explicit `user_id` ownership columns on every tenant-owned row.
- Authenticated identity continues to come only from the verified Supabase token. The server derives the tenant UUID; no request parameter or client header may select a tenant.
- PostgreSQL constraints must prevent cross-tenant relationships. For tenant-owned parent/child records, use composite uniqueness and composite foreign keys that include `user_id`, not merely application-side checks.
- PostgreSQL Row-Level Security is implemented as a database enforcement layer: every tenant table receives a `user_id`, `FORCE ROW LEVEL SECURITY`, and a policy keyed to transaction-local `app.current_user_id`. The application role must be `NOSUPERUSER NOBYPASSRLS` and must not own the tables. Verified Supabase identity remains the only source of the tenant UUID; RLS does not replace the authentication check.
- SQLite's current per-user-file isolation remains available during transition. Engine/connection lifecycle must be bounded and safe under concurrent requests; do not create an unbounded per-tenant engine cache.

## Required implementation sequence

### D1 — Persistence contract and compatibility tests — IMPLEMENTED
1. Introduce a small database module boundary for connection/transaction lifecycle, execution, mapping, and generated IDs.
2. Add SQLAlchemy Core and Alembic dependencies with pinned compatible versions.
3. Port schema definitions into SQLAlchemy metadata and add an Alembic baseline for the current SQLite schema.
4. Preserve the current per-user SQLite file behavior while routing all SQL callsites through the new contract.
5. Convert all SQL callsites to named binds/Core expressions and explicit mapping access; replace every `lastrowid` dependency.
6. Re-run the complete existing API and tenant-isolation suite. No API response shape or user-visible behavior should change.

Implementation note: all SQL callsites in `main.py`, `style_engine.py`, and `production_qa.py` now use SQLAlchemy Core named binds, mapping results, and `RETURNING`. SQLite remains per-account-file mode; the shared PostgreSQL engine sets tenant context with `set_config(..., true)` inside each transaction.

### D2 — SQLite migration and regression gate — IMPLEMENTED
1. Test fresh SQLite database creation from Alembic revisions.
2. Test upgrade of a disposable copy of a pre-existing SQLite database; compare table/column/index definitions and row counts.
3. Test two-account isolation, render-worker tenant context, media lookup, publishing, visual asset plans, presets, and QA.
4. Keep the current local database untouched. Never run migration commands against the owner's actual local database as part of CI or development verification.

### D3 — PostgreSQL schema and integration gate — FOUNDATION AND CORE API MATRIX VERIFIED; PROVIDER/STAGING PENDING
1. Add PostgreSQL-compatible Alembic revisions with `user_id` columns, tenant-aware indexes, unique constraints, and composite foreign keys.
2. Add disposable PostgreSQL integration tests in CI; the PostgreSQL 16 CI service verifies migration upgrade/rollback, all 15 forced-RLS tables, a non-bypass application role, cross-tenant reads, channel identity, composite-FK rejection, transaction-context reset, and API/render isolation. Expand the matrix as remaining API routes are integrated.
3. Review isolation for every route and background task. If RLS is enabled, set tenant context transaction-locally and test reset behavior on success, exception, and connection reuse.
4. Validate generated IDs, JSON/text handling, timestamps, upserts, pagination, and delete/cascade semantics against PostgreSQL.
5. Only then select/configure a managed PostgreSQL provider and deploy a staging environment. No managed provider is selected or configured yet.

### D4 — Owner-data migration (separate, approval-gated project)
1. Inventory the owner's local SQLite databases and media references without modifying them.
2. Create verified, restorable backups and a migration manifest.
3. Copy into a staging target using an explicit owner-to-auth-UUID mapping; preserve IDs/relationships or record deterministic remapping.
4. Compare per-table row counts, relationship integrity, media checksums, and representative API reads.
5. Obtain explicit owner approval before cutover. Keep source databases and media read-only and available for rollback until post-cutover validation is accepted.
6. No automatic import of the existing default SQLite database into a newly registered account.

## Explicit non-goals in this ADR

- No production provider selection or credentials.
- No database dependency/code/schema change in this commit.
- No migration or deletion of existing SQLite databases or media.
- No change to the existing single-instance tenant isolation behavior.
- No claim that the application is ready for public beta.

## Acceptance criteria

- Existing backend tests pass unchanged in behavior after the adapter conversion.
- Alembic can create a fresh SQLite schema and upgrade a disposable legacy SQLite copy.
- Disposable PostgreSQL integration tests pass for all persistence callsites.
- Cross-account API and background-worker tests pass on both backends.
- No application SQL relies on qmark placeholders, `sqlite3.Row`, or `cursor.lastrowid`.
- Production startup never runs implicit schema creation or migration.
- Migration and rollback are proven on disposable data before any owner data is considered.

## Recovery boundary

All work remains on `feature/public-beta-multiuser`. Until D4 is separately approved, the existing local SQLite databases and media remain the source of truth and are not modified. Reverting the adapter work must not require a production data rollback because this ADR itself changes documentation only.
