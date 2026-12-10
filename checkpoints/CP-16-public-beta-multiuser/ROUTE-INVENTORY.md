# CP-16A — API Route and Data Ownership Inventory

**Status:** AUDIT COMPLETE — implementation not yet started.  
**Source reviewed:** `backend/app/main.py`, `backend/app/style_engine.py`, `backend/app/style_recommender.py`, `backend/app/production_qa.py`, `backend/app/database.py`.

This inventory is a security migration checklist. Every endpoint below must be classified and protected before public deployment. Read-only style catalog endpoints may remain public; all user data and production actions require an authenticated owner context.

## Core API routes in main.py

| Route | Method | Data / risk | Required policy |
|---|---|---|---|
| `/api/health` | GET | service status | Public, minimal diagnostics |
| `/api/whisper/status` | GET | engine readiness | Public or authenticated; avoid host detail |
| `/api/whisper/transcribe` | POST | CPU/GPU resource abuse | Auth + per-user limits + global rate limit |
| `/api/dashboard` | GET | aggregate user activity | Auth + owner-scoped counts |
| `/api/ai/script` | POST | Gemini spend | Auth + quota |
| `/api/scripts` | POST/GET | private scripts | Auth + owner-scoped CRUD |
| `/api/ai/ideas` | POST | Gemini spend + stored ideas | Auth + quota + owner scope |
| `/api/ideas` | GET | private idea library | Auth + owner scope |
| `/api/research/sources` | POST/GET | private research | Auth + owner scope |
| `/api/ai/storyboard` | POST | Gemini spend + stored storyboard | Auth + quota + verify script ownership |
| `/api/storyboards` | GET | private storyboards | Auth + owner scope |
| `/api/media` | POST/GET | private uploads and storage cost | Auth + owner scope + quota |
| `/api/media/{media_id}/file` | GET | private file disclosure | Auth + owner check + short-lived download authorization |
| `/api/video/render` | POST | CPU/storage abuse | Auth + owner check for source/audio + queue limits |
| `/api/video/jobs` | GET | private job metadata | Auth + owner scope |
| `/api/video/jobs/{job_id}` | GET | IDOR risk | Auth + owner check |
| `/api/ai/publishing-pack` | POST | Gemini spend + private script | Auth + quota + script owner check |
| `/api/publishing/packs` | GET | private publishing content | Auth + owner scope |
| `/api/publishing/items` | POST/GET | private schedule | Auth + owner scope |
| `/api/publishing/items/{item_id}` | PATCH | IDOR risk | Auth + owner check |
| `/api/system/status` | GET | host path, disk, runtime details | Admin only or safe redacted status |
| `/api/tts/generate` | POST | external TTS cost and storage | Auth + quota + storage limit |

## Style and production routes in style_engine.py

| Route | Method | Required policy |
|---|---|---|
| `/api/styles/catalog` | GET | Public read-only catalog |
| `/api/styles/visual-profiles` | GET | Public read-only catalog |
| `/api/styles/presets` | GET | Public read-only catalog |
| `/api/production/visual-assets/plans` | POST/GET | Auth + owner scope |
| `/api/production/visual-assets/plans/{plan_id}` | GET | Auth + owner check |
| `/api/production/visual-assets/items/{item_id}` | PATCH | Auth + owner check through parent plan |
| `/api/production/muse-pack` | POST | Auth + quota if any metered AI dependency is added; validate request limits |
| `/api/channel-identity` | GET/PUT | Auth + owner-scoped identity; no global singleton |
| `/api/styles/custom-presets` | GET/POST | Auth + owner scope |
| `/api/styles/custom-presets/{preset_id}` | PUT/DELETE | Auth + owner check |

## Style recommender routes

| Route | Method | Required policy |
|---|---|---|
| `/api/styles/recommend` | POST | Public only if strictly stateless and rate-limited; otherwise auth |

## Production QA routes in production_qa.py

| Route | Method | Required policy |
|---|---|---|
| `/api/production/qa/reviews` | POST/GET | Auth + owner scope; verify plan ownership |
| `/api/production/qa/reviews/{review_id}` | GET | Auth + owner check |

## Tables requiring owner identity

- `projects`
- `research_sources`
- `trend_ideas`
- `generated_scripts`
- `storyboards`
- `media_assets`
- `render_jobs`
- `publishing_packs`
- `publishing_items`
- `channel_identity` (replace global singleton with one row per owner)
- `visual_asset_plans`
- `visual_asset_items` (ownership must be enforced through parent plan or duplicated owner key)
- `production_qa_reviews` (ownership must be enforced through parent plan or duplicated owner key)
- `custom_style_presets`

Operational `checkpoint_events` must be admin-only or removed from user-facing paths. Static style catalogs are shared read-only assets and do not require owner IDs.

## Non-negotiable authorization rules

1. Derive `user_id` only from a cryptographically verified bearer token. Never accept owner IDs from request bodies, query strings, or frontend state as authority.
2. Use owner-scoped SQL in every read/write statement. Do not fetch by numeric ID first and check later where the query can be scoped directly.
3. For child records, verify the parent row belongs to the current owner in the same transaction.
4. Render workers must carry the authenticated owner ID into the queued job and re-check ownership before processing source and audio files.
5. File downloads must check ownership before opening storage objects. Public bucket URLs are not acceptable for private user media.
6. Keep Supabase service-role credentials and Gemini credentials exclusively in backend environment secrets.
7. Never migrate the current local owner's data into a shared public tenant without a backup and an explicit owner mapping.
8. Do not expose `/api/system/status` filesystem paths or detailed host diagnostics to ordinary users.

## Test matrix to add before release

- Anonymous request denied for every protected route.
- Account A cannot read, modify, delete, render, or download account B resources by guessing IDs.
- Account A cannot attach B's script ID to a storyboard or publishing pack.
- Account A cannot use B's media ID as render source or voice-over.
- Child records cannot be accessed by manipulating plan, preset, job, or review IDs.
- Logout removes access; expired/revoked tokens are rejected.
- AI and upload quotas reject excess usage server-side.
- Restart/redeploy preserves database and media; backup restore test passes.
