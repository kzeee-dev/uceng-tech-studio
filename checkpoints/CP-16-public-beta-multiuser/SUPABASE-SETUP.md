# Supabase setup for UCENG TECH STUDIO beta

## 1. Create a Supabase project

Create a project in Supabase and keep the project URL and public anon/publishable key available. The backend and frontend use the same project. Do not use or expose the `service_role` key.

## 2. Configure email authentication

In Supabase Authentication:
- Enable Email provider.
- Keep email confirmation enabled for the beta.
- Configure the site URL and allowed redirect URLs for the final frontend domain.
- Configure SMTP before inviting external testers if the default email delivery limits are insufficient.

The app supports email/password registration, login, logout, and password recovery. A newly registered account may need to verify its email before it can log in.

## 3. Configure the frontend

Copy `frontend/.env.example` to `frontend/.env.local` and set:

- `VITE_SUPABASE_URL`: the project URL.
- `VITE_SUPABASE_ANON_KEY`: the public anon/publishable key.

These values are public client configuration. Never put a service-role key or Gemini API key in a Vite variable.

## 4. Configure the backend

Copy `backend/.env.example` to `backend/.env` and set:

- `SUPABASE_URL`: the same project URL.
- `SUPABASE_ANON_KEY`: the same public anon/publishable key.
- `GEMINI_API_KEY`: server-only Gemini key, if AI features are enabled.

The backend independently validates each bearer token with Supabase Auth. It does not trust user IDs sent by the browser.

## 5. Current workspace isolation model and production boundary

The branch now includes two supported data modes:

- Development mode: isolated SQLite files per verified Supabase UUID.
- Shared mode: PostgreSQL with tenant ownership columns, composite tenant-aware foreign keys, forced RLS, and transaction-local tenant context. Alembic migrations must be applied to a new empty schema with a separate migration-owner credential; the app must use a non-owner, non-superuser, non-BYPASSRLS role.

Private media storage supports local development and an S3-compatible backend. PostgreSQL render requests use a durable database queue and a separately supervised worker. Media storage quotas and persistent per-account minute/day budgets for AI, Whisper, TTS, and rendering are enforced by the backend.

- Set `APP_ENV=production` only after PostgreSQL, private S3, Supabase Auth, and exact HTTPS CORS origins are configured. The backend validates these settings at startup and refuses to run in production with SQLite/local media, missing Supabase configuration, wildcard or non-HTTPS CORS, or migration-owner credentials in the app environment.

Before public deployment:
- provision managed PostgreSQL and a private S3-compatible bucket; no production provider or credentials are configured in this repository;
- deploy the backend API and render worker as separate supervised services, with HTTPS and exact CORS/redirect origins;
- run real Supabase registration/login and two-account end-to-end tests against the staging deployment;
- test object-store access, restart recovery, rate limits, quota boundaries, backups, and restore;
- decide and rehearse a separate, backup-verified migration path for the existing local owner's SQLite data.

Do not deploy on ephemeral local storage or invite testers until those release gates pass.
