# CP-16 — Public Beta Multi-User Readiness

**Status:** CP-16A COMPLETE; CP-16B IMPLEMENTED; CP-16C SQLITE INTERIM ISOLATION IMPLEMENTED; CP-16D DATABASE/RLS/STORAGE/QUEUE/UPLOAD/USAGE-CONTROL IMPLEMENTATION COMPLETE AND CI-VERIFIED; CP-16E STAGING/DEPLOYMENT NOT STARTED.  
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
- In SQLite development mode, media binaries remain on the local storage adapter while metadata and access lookups are tenant-scoped. Per-account storage quotas are now enforced before reservation. This remains an interim single-instance arrangement; use the S3-compatible private adapter for durable multi-instance production.
- Background render jobs explicitly re-enter the originating account's database context before reading or writing records.
- Added tests for unique tenant database paths and cross-account script isolation.

### Important boundary

This is an interim **single-instance SQLite isolation model**, not the final production data architecture. It requires a persistent local volume and a single application instance. It is not suitable for horizontally scaled or ephemeral hosting. PostgreSQL and durable object storage remain required for production rollout.

## Verification status — AUTOMATED CI PASS; REAL SUPABASE E2E PENDING

- Latest full verification: run `48814245826` on commit `1664d7e6c7f37ec9c4990053b64cb57314da7a80`; frontend build PASS, backend pytest PASS (including media inventory mismatch/legacy regression), clean source package PASS, backend Docker image build PASS, non-root API container smoke test PASS, and artifact upload PASS. All three jobs (`frontend`, `backend`, `package`) completed successfully. [Latest CI run](https://github.com/kzeee-dev/uceng-tech-studio/actions/runs/48814245826).
- Production CORS allowlist is now environment-configurable with `CORS_ALLOWED_ORIGINS`; localhost remains the development default. The exact deployed origin still needs configuration and verification.
- No real Supabase project credentials have been configured or tested.
- No real two-account end-to-end test has been performed.

Do not announce the app as public-beta ready or invite testers until backend tests, frontend build, real Supabase registration/login, and two-account tests pass.

## CP-16D — Production persistence and operations — IMPLEMENTATION COMPLETE; EXTERNAL DEPLOYMENT PENDING

- Completed initial media/render/TTS path audit; see `MEDIA-STORAGE-AUDIT.md`. Added a provider-neutral `MediaStorage` interface with local and S3-compatible adapters; uploads, authenticated streamed downloads, render source/output, and TTS now use it. The S3 adapter uses private object operations without public ACLs; object keys include the verified owner UUID as defense-in-depth. The default remains local storage; no S3 provider, bucket, or credentials are configured. Per-account media capacity is reserved transactionally and released on failed upload/render; abandoned `uploading` reservations older than 24 hours are now reconciled per tenant on authenticated API activity; a read-only paginated bucket inventory command now reports orphan keys, missing objects, and size mismatches; trusted end-to-end checksum verification is now implemented through upload-time SHA-256 persistence and streamed S3 readback; legacy rows without a digest remain explicitly unverified.
- Added a durable PostgreSQL render queue (`render_queue`) and separate worker (`python -m app.render_worker`). PostgreSQL render requests enqueue in the same transaction as `render_jobs`; the worker claims with `FOR UPDATE SKIP LOCKED`, restores verified tenant context, renews leases, and recovers stale claims. SQLite development mode still uses local in-process `BackgroundTasks`. The worker has passed disposable PostgreSQL API integration tests but is not deployed/supervised in staging.
- Added environment-configurable exact CORS origins; see `CORS_ALLOWED_ORIGINS` in `backend/.env.example`. Wildcard origins are rejected.
- Added production startup guards: the API requires PostgreSQL with TLS, S3 storage/bucket (custom endpoints must use HTTPS), Supabase Auth settings, exact public HTTPS CORS origins, positive quotas/budgets, and no migration-owner URL in the app process. The API and worker verify their runtime PostgreSQL login is non-superuser, `NOBYPASSRLS`, does not own the schema/tables, and has no schema `CREATE` privilege. The worker has a separate production guard for PostgreSQL/S3 and does not require browser-auth/CORS secrets. Invalid or partial S3 credentials are rejected. Development defaults remain available when `APP_ENV=development`.
- Added the production persistence architecture proposal at `PRODUCTION-PERSISTENCE-ARCHITECTURE.md`, the database adapter/SQL call-site inventory at `DATABASE-ADAPTER-INVENTORY.md`, accepted `ADR-001-DATABASE-PORTABILITY.md`, and `POSTGRESQL-DEPLOYMENT-GUIDE.md`. D1 pins SQLAlchemy 2.0.44, Alembic 1.17.2, and psycopg 3.2.13; defines Core metadata for all 15 legacy tables; adds Alembic baseline plus disposable SQLite upgrade/downgrade and schema-parity tests; and provides bounded SQLite and shared PostgreSQL Core transaction modes. All SQL callsites in `main.py`, `style_engine.py`, and `production_qa.py` use named binds, mapping results, and `RETURNING`; no production route depends on qmark placeholders or `lastrowid`.
- D3 adds Alembic revisions `0002_postgres_tenant_rls`, `0003_durable_render_queue`, `0004_render_audio_reference`, and `0005_media_upload_state`: all 15 tenant data tables receive `user_id`, composite tenant-aware keys/foreign keys, and forced RLS. The API usage-budget migration `0006_api_rate_limits` adds an additional forced-RLS operational table for persistent usage counters. Expensive endpoints enforce per-account minute/day budgets, and PostgreSQL render creation serializes per tenant with an advisory transaction lock and caps queued/processing jobs at `RENDER_CONCURRENT_JOBS_PER_USER` (default 2). Each PostgreSQL transaction receives only the verified Supabase UUID through transaction-local `set_config`; an absent/empty context denies reads and writes. The tenant migration refuses any non-empty application table. CI runs a disposable PostgreSQL 16 service and verifies migrations/rollback, RLS flags, non-bypass app role, cross-tenant FK rejection, API routes, private media, publishing, render worker, visual plans, QA, usage-limit isolation, and refusal to migrate populated legacy tables. No managed PostgreSQL provider, production database, S3 bucket, or user-data migration has been configured.
- Added an API regression test proving account B cannot list or download account A's uploaded media and cannot see account A's publishing item. Backend CI reports `80 passed, 3 warnings` on commit `fec8ec4dcfbb704ef5a3a0c71d4d195b6ba33e69`. A second regression test verifies that the background render worker restores account A's tenant context and that account B cannot read its render job or output metadata.
- Latest CORS hardening and regression test commits: `59f1862a538c8a9602b8780953a830261b91523a`, `c98904f074053a44288460c9ef90855dc778a6c6`.


- Select a managed PostgreSQL provider, region, and production deployment plan; no provider is selected.
- Run real Supabase registration/login and two-account E2E against a staging deployment.
- Select and configure the actual private S3-compatible provider/bucket; enable lifecycle and backup controls; run the implemented read-only bucket inventory/checksum audit with a dedicated cross-tenant audit identity. Per-tenant stale upload reservations older than 24 hours are already reconciled on authenticated API activity.
- Deploy/supervise the durable PostgreSQL render worker and validate concurrency, restart recovery, idempotency, bounded retry behavior, and output cleanup. Per-account active-render concurrency caps are already implemented.
- Add render compute-time budgets, AI token/cost metering, distributed abuse controls, and operational alerting; persistent request-rate budgets and per-account active-render ceilings are implemented.
- Configure backups and complete a restore drill.
- Design a verified, approval-gated migration path for the existing local owner's SQLite data.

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
- AI, Whisper, TTS, render request budgets, active-render ceiling, and upload/storage limits are enforced server-side.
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
- Shared PostgreSQL connection mode and psycopg configuration: `3b78565f605fe347271f889a3acadb33f8d5c5f8`, `9982fa286da337e935d270380f5ec8331d08f6e5`.
- PostgreSQL tenant ownership and forced-RLS migration: `8b4605a5013a27b2f694e18e314649586de01bf6`, hardened empty-context handling `6a1e814ede429b6ff52453dadc5c4334a1d48b29`.
- Private local/S3-compatible storage adapter and route integration: `6395371edcebfb2b9f19955278c9ca3520b267b3`, `e5007a42f617acd805b6c4ab6fcfdfe9c3a8e04b`, `e68db9c1f27c6409af38b5801aa8cf32f59977c8`.
- Durable render queue, persisted audio reference, and worker lease recovery: `329d2ff5c509690d81a5d57fdd0aa73672926568`, `2f72c61e61254f332da313964884bcf268ad7dfa`, `3576bc37e9c3097d0e76ccac654626dc12bb6451`, `c0866a2180d6ce46a695abefe52127a45a9b8552`, `9b48f346a7e24c769791b983bbaac7da2abe7645`.
- PostgreSQL disposable CI service and integration tests: `4a71cb6563323276c53cfb41d08c5cf6666af87d`, `7b6e6fc5c1db500d5b1878179219ffe080da001f`, `26d04ade60d9e97797e42e2cca27a918b5d6838c`, `d12669470550ad75920de61a76fa8c36148a140d`, `85597c043bfb111485d61981ecdd6bb14aa2d67e`.
- PostgreSQL role safety and deployment guide: `ea2906ecf8c16f83521f18831d50ba853cca4d61`.
- SQLAlchemy Core legacy schema metadata and parity tests: `4ef39bfac229e3192ba15e7b3db96b62f4448d6b`, `f08e301734b3d0226cbe607d3ebc42b1573e7f60`, `8fea0b24d70d7e3bb542effb64c16519fe955602`.
- Alembic baseline and disposable SQLite migration tests: `39e1054921b314ade5343d7db046921a6a42a999`, `b045b5d844a7080ee20b4f82c3b4f82d7ce038c1`, `053f5a4be7a600a08fc0dc87b5a5eaaa6e03c460`, `22792905c1e7ea73d4e14e45616925cc15395e0d`, `aac5e8d4a0cafc2bd44178f253911f427e93cea4`.
- Bounded SQLAlchemy Core SQLite adapter: `04ed38cfa0e6a1caea9734b1f7285b924e53ed62`.
- Production QA SQLAlchemy Core migration: `4941d40d6812c5169082b8246d0e403c3ea8b724`.
- Style engine SQLAlchemy Core migration: `6ae01ba3a89a362314af39acab708ac07d301b85`.

- CORS environment configuration: `e21a93215bc6d1218540884d3f4c87f1124cfa99`, `e370f695c25a6fc4fd9eb436a7e498e8a7f4e585`, `322239f72b93c545d22b5a69cf78281bae783168`.
- Storage lifecycle metadata and per-account quota enforcement: `6303f14dcd8bdde3967953320d1f2b7a6f4aed93`, `da4ecf8a4bd8617180cc13a8adab8eeaac982f7e`, `aef1f8316ecf87e1f453fd609609a18eff37723c`, `b73b5ff6f08f6502ca011c6cd713ae63cb40d26e`, `2ed6b3c71622276df91457fdcfcf19f59efc5e3d`, `f13f423949cbc38186a9679c729480a5e2794c07`, `5fada48d5f6b01a151d1a88fb11363d154ff2abb`, `a12593c6658e58a7f1e750204868a2933ee216db`, `94ab837fe3b69394160db94cb09f1876e7f0426e`.
- Schema parity assertion correction for `media_assets.upload_status`: `e333141064c31fd8e8015aa509e3cb77b8e5897c`; verified by CI run `48580913861` with backend 94 passed, frontend PASS, source package PASS.
- Upload signature validation and regression tests: `e9444dbb29022f7d7f0d68a3450edacdc5f8cb82`, `7b700ab09c79d0d8fd1fe741b07cb54f07e6c41b`, `ea09d1b94f401fcc05603262cfb63cc26198f8e9`, `73fdb1fbfc1b50f832c268d86d7b2093432a6d91`.
- Streaming media upload and validated Whisper ingestion: `42e677fe04dbe020cf011bf81fbda073293eae08`, `5acdee3f664730fc91d2d7ea04172c96628061cf`, `c8100c27cb5370b3248521ef595a8222a0394176`, `8a9e586dfa78020c4ae6a59f81f9db8a4f97afbe`, `8fa9383de988ec8ef5bebb923fcbd3cca75ce340`.
- Earlier full verification run `48590041733`: backend `113 passed, 3 warnings`, frontend PASS, source package PASS; it verified the Alembic migration URL override and migration-env regression test. Superseded by run `48591216081` above.
- Persistent per-tenant minute/day usage budgets for AI, Whisper, render, and TTS: `26707b1c9bf33ff9fb54ded9be2e1ab90f79a64c`, migration `0006_api_rate_limits`, `05ec7e39fe37ea76412049d6b385c68aebf0a236`, and PostgreSQL RLS test `b092ec56a6b11cf46af6a5cb861c3f8012624868`.
- Production PostgreSQL TLS, S3 HTTPS endpoint, and exact-origin validation: `1534986c25c3c2f43f81e30beb32d982b3f2c957`, `9b6567aa75e3d464b70f7678dbdb7728d3c93219`, `426ec1b098b4b940db810c97e468e26a03be64b6`, `b8237c179fa4e4a035a017d031316a8213696f47`, `a30c48fa68467bdbcc516fc05fcb3704334e1e47`, `dffb4facc817ae5275a2f736d80aaf9c2714fc47`, `17dd4062adcce914a582dcfcd198a8e401a31768`.
- Separate API/worker PostgreSQL roles and queue privilege split; production role self-check at API/worker startup, including PostgreSQL DDL/ownership negative tests: `4c2bbf82ffcf2808bd3e5733f495019539d56a06`, `54cc905cb6a1910dcf3a48a23b2a7b8d8ae39a30`, `810628986764edc11e00b925420ca7aa1f8e3dc1`, `b6c6158e05e6d881b178ac73936f92dd86ceb004`, `25c61dae7e9b6856ab4ab5d4820cdaa473714851`, `b1001a0dcc45405f26bf72c7ecbef65488d9839c`, `59d3f2d9f42f29e7782bda5ca60ad787809363ab`, `3d998d83aa041b732cd34a9e81eea82335dfdf87`, `f9f2704b15006140a2d998e900ebbe50e908cf61`, `0594b360250af3ed188af6447f738efdec0a48b8`.
- Backup/restore and role-safety runbook: `dcf677e4cf8e5668e713d38488fe69e830ae24e8`, `b10af48987ab99206d40f6e7dcdb860ad4b2b29d`, `bcf4be13f673a6da82682937c12d22ada8f55eed`, `f40a8d91dafc84a994f0dd3abfd30df25d1da6ab`.
- Alembic migration URL override and regression test: `cffe454fa07d3e2bd95e01d00c99d973c2d993f3`, `588dae37890c51340c74aaf1e851e304b954a653`.
- Backend container and package completeness: `23439a430054c3c98734f75eae5d15d0187d5b04`, `466e39fb085af11ac238440abae558514623e99c`, `6cca38211df2ed89aa7e34489e52c0c6a9bc0382`, `540a6e36306abf3b15a31e31cdd5a557366346a2`; Docker build, health smoke, and dedicated non-root UID checks pass in the latest CI.
- Per-account concurrent render cap and regression test: `533a693d880352a7dc6f1ccdf991616fc1a0856b`, `41f6037140fa41150bebaf8eaf6d5b3fc61d7995`, `66928572beca229a947e2b1d4fb7929d4be700b5`.
- Production startup configuration guard and regression tests: `672b68af5c978380a6212677ea0f13ac7e6d85b0`, `eda371872b0ecdbeb8306805a591f71927aff1dd`, `d47a786bc57c5a8d832955f5b4c163adc9be99e4`, `861084f74e28fdf9929ef3f86d39fff074e9edaf`, `a855d28dca9bd9309c18392f3a74e8bd91fc71b6`.
- Stale per-tenant upload reservation/object reconciliation: `65189db26420210da20876a47f88609f6339d6d5`, `3dc0df9b94f9dc9552fd958efa1c6b9ffad3a9fb`.
- CI runtime actions updated to Node 24-compatible major versions (`checkout@v5`, `setup-python@v6`, `setup-node@v5`): `f5efabcc2fd45a0fae12713ceeb9967ad4670998`.
- Earlier baseline CI run `48583388506`: backend `111 passed, 3 warnings`, frontend PASS, clean source package PASS; superseded by the newer 113-test verification above.

- Read-only S3-compatible bucket inventory command and operational limitations documented: `4f781b7703678511b25c570a56fc6e8e06e74944`, `47a769067fca7215dbe0d916cffb13b3da5889bd`. It requires a separate cross-tenant audit identity, performs no deletion, and has not been run against a real provider. It now verifies upload-time SHA-256 digests by streaming object bytes; legacy rows without a digest are reported as unavailable and are not counted as verified.


## CP-16D integrity checkpoint — IMPLEMENTED; CI VERIFIED

- Migration `0007_media_sha256` adds a nullable SHA-256 column. Existing media rows are preserved and remain NULL rather than receiving fabricated/backfilled checksums.
- Standard uploads, TTS output, and rendered video output persist SHA-256 calculated from server-side file bytes before the object is stored.
- S3 inventory streams stored object content and compares the computed digest with the trusted database value; S3 ETags are not used as checksums.
- Checksum mismatches now affect the inventory command's non-zero findings exit code. The audit remains read-only and never deletes objects.
- Added regression coverage for complete-stream hashing with position restoration, metadata parity, and Alembic upgrade presence.
- Implementation commits: `474e788731bd38f998d1eed57e0ca4bc1e86e531`, `83ad143791e713b685569f88f7f8ebe6dad40177`.
- Full GitHub Actions run `48701871797` on commit `70781376d2b2c9efc90e36ce1bef2a16678573d3` completed successfully: backend tests PASS, frontend build PASS, clean source package PASS, Docker image build PASS, non-root API smoke test PASS, and artifact upload PASS.
- The feature branch remains separate. The base branch `feature/intelligent-content-style-engine` was not changed. This does not complete public-beta readiness: real S3 inventory, provider setup, staging, and two-account E2E are still pending.


## CP-16D follow-up verification — 2026-12-11

- Latest full GitHub Actions run `48712900878` on commit `6c20d5a488b663443ad2c4f0ca4c9ca1a2ccce50` completed successfully: backend, frontend, and package jobs all PASS. Package artifact `uceng-tech-studio-v0.5.0`: 322,221 bytes; Docker image build and non-root API smoke test passed.
- Reconciled the deployment, media audit, and persistence architecture documents with migration `0007_media_sha256` and the implemented read-only streamed SHA-256 inventory. Legacy NULL checksums are clearly documented as unverified.
- No production provider was provisioned or contacted. Remaining CP-16E work still requires explicit provider selection/configuration and staging credentials; do not publish the beta or migrate local owner data.


## CP-16D follow-up — checksum audit test and full package verification

- Extracted the inventory comparison into a pure, read-only `audit_objects` helper and added regression coverage for matching checksums, checksum mismatch, legacy NULL checksum, missing database object, and orphan bucket object.
- Commit: `1664d7e6c7f37ec9c4990053b64cb57314da7a80` (`Test read-only media inventory checksum findings`).
- Full CI run `48814245826` completed successfully across frontend, backend, Docker build, non-root API smoke test, and artifact upload.
- This verifies deterministic test behavior only; the inventory has not been run against a real S3-compatible provider.
