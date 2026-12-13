# CP-17 — Catalog Structure

The runtime catalogs are stored in `backend/app/style_catalog/`:

- `narrative_styles.id.json`: 100 stable narrative style IDs across 10 categories.
- `visual_profiles.id.json`: 15 visual profiles with canvas, background, subtitle, color, motion, audio, and branding directions.
- `complete_presets.id.json`: 12 curated narrative + visual combinations.

Catalogs are UTF-8 JSON, versioned with `schema_version: 1`. IDs are stable identifiers; display names and descriptions can be localized. The API validates requested IDs against the catalogs and rejects unknown IDs with HTTP 422.

## Editorial safety

Style presets do not guarantee virality. Fact-checking, source quality, rights clearance, audience fit, and final human review remain required. True-crime, science, finance, and news styles must preserve uncertainty and avoid unsupported claims.

## Muse boundary

The production pack is a manual handoff. It includes the clean narration and a combined prompt with global visual direction and per-scene instructions. The user must confirm Muse's actual support for aspect ratio, subtitle fonts/animation, transitions, audio mixing, watermark placement, and other controls.
