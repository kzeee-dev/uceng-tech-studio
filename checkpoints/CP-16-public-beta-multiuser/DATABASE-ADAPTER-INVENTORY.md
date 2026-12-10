# CP-16D-02 — Database Adapter and SQL Call-Site Inventory

**Status:** INITIAL INVENTORY COMPLETE — REQUIRES RE-VERIFICATION DURING IMPLEMENTATION  
**Branch:** `feature/public-beta-multiuser`  
**Baseline:** `c98904f074053a44288460c9ef90855dc778a6c6`

## 1. Current database boundary

The current adapter is `backend/app/database.py`:
- `active_database_path()` chooses the default SQLite file or tenant UUID file through a ContextVar.
- `initialize_database()` creates all tables with SQLite-specific DDL.
- `database_connection()` opens `sqlite3.connect`, sets `sqlite3.Row`, yields a raw connection, commits on normal exit, and closes.
- Callers use `conn.execute(...)`, `fetchone()`, `fetchall()`, `cursor.lastrowid`, and SQLite positional `?` placeholders.

This contract is not directly portable to PostgreSQL. In particular, generated IDs, row mapping, placeholder syntax, connection lifecycle, DDL, and upsert behavior need deliberate treatment.

## 2. SQL call-site map

### `backend/app/main.py`

Database access covers:
- health/dashboard aggregate queries;
- generated scripts and trend ideas;
- research sources and storyboards;
- media asset insert/list/lookup/download;
- render job create/list/status updates and media linkage;
- publishing packs and publishing items;
- TTS output registration.

The module contains many `?` placeholders and relies on `cursor.lastrowid`. Render processing currently changes job status and accesses source/output media through the same connection API. Media paths are currently resolved locally and returned with `FileResponse`.

### `backend/app/style_engine.py`

Database access covers:
- visual asset plan and item creation/listing;
- plan/item reads and item status updates;
- channel identity singleton read/insert/upsert;
- custom style preset create/list/update/delete.

It uses `?` placeholders, `cursor.lastrowid`, row-name indexing, and SQLite-style `ON CONFLICT(id) DO UPDATE ... excluded` syntax. The singleton key `id = 1` must become tenant-scoped in a shared PostgreSQL schema.

### `backend/app/production_qa.py`

Database access covers:
- plan and asset-item reads;
- production QA review insertion;
- review listing/detail joins.

It uses the shared connection contract, positional placeholders, and `cursor.lastrowid`.

### Other backend modules

- `auth.py`, `config.py`, `style_recommender.py`, `ai.py`, `tts.py`, `video_factory.py`, and `whisper_service.py` showed no direct SQL execution in the inspected source.
- `database.py` itself owns the SQLite DDL and connection implementation.

## 3. Required schema work

The SQLite schema currently creates these application tables:
`projects`, `checkpoint_events`, `research_sources`, `trend_ideas`, `generated_scripts`, `storyboards`, `media_assets`, `render_jobs`, `publishing_packs`, `publishing_items`, `channel_identity`, `visual_asset_plans`, `visual_asset_items`, `production_qa_reviews`, and `custom_style_presets`.

For a shared PostgreSQL database, tenant-owned rows need an explicit `user_id` and tenant-aware indexes/constraints. Existing foreign-key relationships must be strengthened to prevent cross-tenant references, including:
- `storyboards.script_id` → `generated_scripts`;
- `render_jobs.source_media_id` and `output_media_id` → `media_assets`;
- `publishing_packs.script_id` → `generated_scripts`;
- `visual_asset_items.plan_id` → `visual_asset_plans`;
- `production_qa_reviews.plan_id` → `visual_asset_plans`.

Some current tables do not declare foreign keys despite logical relationships. The full schema and API behavior must be reviewed before adding constraints or changing delete behavior.

## 4. Adapter migration requirements

Before replacing SQLite:
1. Define a narrow adapter contract for connection/transaction, execute, row mapping, generated IDs, and pagination.
2. Choose a consistent placeholder strategy and remove implicit dependence on SQLite cursor behavior.
3. Decide whether application modules will use SQLAlchemy Core/ORM or a small explicit DB-API adapter. Do not mix both styles ad hoc.
4. Keep a SQLite implementation for local development and existing tests.
5. Add PostgreSQL integration tests against a disposable database and run the same API-level tenant isolation suite against both backends.
6. Keep DDL in ordered versioned migrations; do not run `CREATE TABLE IF NOT EXISTS` as an implicit production migration mechanism.

## 5. Known risks / open questions

- The route inventory and SQL inventory must be cross-checked before changing tenant ownership.
- The current table set includes a few general workspace tables whose API usage and tenant ownership should be verified explicitly.
- SQLite integer autoincrement semantics and PostgreSQL identity/sequence behavior differ.
- Current code may depend on SQLite's permissive typing or conflict behavior beyond the inspected call sites; integration tests must expose those differences.
- This is a source-level inventory, not a complete runtime query trace. Re-run it after any database-related changes.

## 6. Safety boundary

No dependencies, schema, database files, or media files were changed by this inventory. The local SQLite implementation remains the active baseline. No user records have been migrated.
