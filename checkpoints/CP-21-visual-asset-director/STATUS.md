# CP-21 — Visual Asset Director

Status: IMPLEMENTED — automated CI validation pending (no CP-21 run has executed yet).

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
- First CP-21 CI run #48335220698: 55 passed, 1 failed. Root cause: substring matching treated the word 'menu' inside 'menunjukkan' as a software cue, misclassifying a chart scene as screen recording. Fixed with whole-word/phrase matching in both scene and asset classifiers; added a regression assertion for the scene visual kind. Full revalidation has been queued by the updated pull-request revision; record results after completion.
- On-device UI/runtime smoke test: pending.
