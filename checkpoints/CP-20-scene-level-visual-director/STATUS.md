# CP-20 — Scene-Level Visual Director

Status: IMPLEMENTED — automated CI PASS (run #48332858481).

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

## Automated CI result
- Backend pytest: PASS (51 tests).
- Frontend TypeScript/Vite production build: PASS.
- Clean source package assembly and artifact upload: PASS.
- Workflow: https://github.com/kzeee-dev/uceng-tech-studio/actions/runs/48332858481
- Artifact: uceng-tech-studio-v0.5.0 (214,043 bytes).
- SHA-256: 9398de045dfa753e2129da7669b206bb1277f5ee25d925d4e7a17b10a657795f
- Expires: 2027-01-08.

The first CI run exposed a classification-priority issue for scenes mentioning both security settings and software UI. The director now prioritizes risk/evidence cues before generic UI cues; the corrected run above passed.
