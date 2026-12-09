# CP-20 — Scene-Level Visual Director

Status: IMPLEMENTED — automated CI re-validation in progress after classifier priority fix.

## Delivered
- Enriches each storyboard scene with a context-matched visual type (authentic software UI, evidence/chart, historical archive/reconstruction, evidence-led investigation, or contextual B-roll/explanatory graphic).
- Adds shot type, composition, camera movement guidance, environment, lighting, visual density, subtitle-safe area, transition, and continuity notes.
- Integrates scene directions into the existing Muse Production Pack and prompt, preserving original narration text.
- Adds per-scene direction cards to the Style & Muse workspace.

## Guardrails
- Deterministic text direction only; this does not generate images, footage, or audio.
- Software UI, evidence, charts, archive footage, and factual depictions must be authentic and checked. Do not present reconstruction as original archive.
- No unsupported claims or invented source assets; user reviews all scenes before manual Muse handoff.
- Muse remains external/manual and may not implement every direction.

## Verification
- Added backend tests for scene type, shot, composition, continuity, prompt output, and risk/evidence context.
- Automated backend, frontend build, and packaging CI pending.
- On-device UI/runtime smoke test remains pending.
