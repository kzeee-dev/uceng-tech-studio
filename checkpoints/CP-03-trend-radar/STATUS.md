# CP-03 — Trend Radar

Status: IMPLEMENTED — CI VERIFICATION PENDING
Version: 0.5.0
Base: CP-02

## Scope
- Gemini-powered editorial ideation from a user-provided niche and audience.
- Structured idea output: title, angle, audience, format, hook, and validation note.
- SQLite persistence in trend_ideas.
- GET /api/ideas retrieves saved ideas; POST /api/ai/ideas generates and saves ideas.
- Responsive Trend Radar UI with idea history and copy-topic action.

## Data integrity
- AI suggestions are explicitly labeled as editorial ideas, not verified live trends.
- No live popularity, view counts, rankings, or platform trend claims are fabricated.
- Claims and current facts must be independently verified before production.

## Verification
- Automated tests cover missing Gemini key and generated idea persistence/listing.
- GitHub Actions runs 47844793512, 47844803196, 47844833003, and 47844858562 are in progress at the time this checkpoint was written.
- Live Gemini API request and real browser/device validation remain pending.

## Recovery
- CP-02 baseline: commit d10de02150d8b6acafe23f0636d9e9fc55793d22.
- Existing scripts and SQLite data are not deleted by this feature.
