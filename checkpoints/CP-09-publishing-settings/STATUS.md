# CP-09 — Publishing Planner and System Settings

## Delivered
- SQLite persistence for planned publishing items.
- Create/list calendar items for YouTube and Facebook with title, format, caption, and timezone-aware scheduled timestamp.
- Local review states: draft, scheduled, ready.
- Update state endpoint; no external posting or platform API credentials are used.
- System diagnostics report database, Gemini configured boolean/model, FFmpeg availability/version, media path, and free disk storage.
- Diagnostics never return the Gemini API key.
- Frontend Publishing and Settings navigation now have working screens.

## Safety
- A "ready" state means ready for the creator's review only; it does not trigger publishing.
- No automatic posting, OAuth, or external platform action is implemented.

## Verification
**PASS — CI VERIFIED**
- Backend tests cover calendar create/list/status update, timezone validation, missing item, and secret-safe diagnostics.
- Backend and frontend checks passed in GitHub Actions run 47856227697 after the TypeScript compatibility fix.
- Phone runtime verification remains outstanding.
