# CP-21 — Visual Asset Director

Status: IMPLEMENTED — GitHub Actions CI PASS; on-device smoke test pending.

## Delivered
- Deterministic per-scene asset briefs attached to Scene-Level Visual Director output and the Muse Production Pack.
- Asset classification: authentic screen recording, verified existing evidence, chart, documentary B-roll/archive, explanatory diagram, or conceptual AI image.
- Each brief includes asset ID, scene number, priority, rationale, subject brief, a type-specific generation/capture prompt, continuity group, continuity requirements, verification requirements, and an explicit not-yet-created/sourced status.
- Style & Muse displays the asset brief under each scene; the complete instructions are included in the manual Muse prompt.

## Guardrails
- Software demonstrations use actual screen recordings; do not fabricate application UI with AI.
- Charts must use supplied/verified values; missing data stays marked as DATA DIPERLUKAN.
- Historical archive and generated reconstructions must be distinguished; verify date, location, rights, and provenance.
- Risk, security, privacy, and fraud topics require verifiable source material; mask personal data and never fabricate evidence.
- Conceptual AI images are illustrative, not documentary proof.
- This stage creates instructions only. It does not generate, fetch, download, or license assets, and Muse remains a manual external handoff.

## Verification
- Added tests for software capture, no fabricated chart values, archive/reconstruction labeling and rights checks, evidence/privacy safeguards, and prompt/continuity integration.
- The last available CI run (#48332895038) completed before the CP-21 commits and ran the prior 51-test suite; it does not validate CP-21.
- First CP-21 CI run #48335220698 exposed a false positive: substring matching treated 'menu' inside 'menunjukkan' as a software cue. Fixed by using whole-word/phrase matching in both scene and asset classifiers; added a regression assertion for the scene visual kind.
- Revalidation run #48335686925: PASS — backend pytest 56 passed, frontend TypeScript + Vite production build PASS, clean source package assembly PASS, artifact upload PASS.
- Tested commit: 6509c99343ec7b2851360879d8fe248960debab1.
- Artifact: uceng-tech-studio-v0.5.0; 219,120 bytes; SHA-256 66119b96be83ae69344690bc240a0ebfb65590987379571c0bb6877373ee7d33; expires 2027-01-08 15:24:32 UTC.
- On-device UI/runtime smoke test: pending.
