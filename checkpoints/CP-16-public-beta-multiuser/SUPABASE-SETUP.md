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

## 5. Current workspace isolation model and limitations

The beta branch currently uses one SQLite database file per verified Supabase UUID. Each protected API request selects the database from the server-verified identity. The existing local owner database is not automatically imported into any new account.

Media binaries still reside in a shared local media directory, but metadata and access lookup are performed inside the requesting account's isolated database; generated filenames are random UUIDs. This is an interim single-instance model, not a final multi-instance production storage design.

Before public deployment:
- use a persistent volume or migrate to PostgreSQL plus durable object storage;
- configure the exact production CORS origin and Supabase redirect URLs;
- test two real accounts against every data route, including uploads, media downloads, render jobs, Muse production plans, presets, and QA reviews;
- test restart, restore, storage quotas, AI quotas, and abuse limits.

Do not deploy on ephemeral storage or invite testers until those release gates pass.
