# CP-19 — Context-to-Style Recommendation Engine

Status: IMPLEMENTED — CI validation pending.

## Scope
- Deterministic topic-to-style recommendation endpoint: POST /api/styles/recommend.
- Classifies topic signals into programming, AI/technology, investigation, documentary/history, science, and business domains.
- Recommends compatible narrative + visual profile combinations with matched terms, rationale, audience guidance, and format guidance.
- Supports intent hints (explain, tutorial, investigate, story) without forcing unrelated styles.
- Exposes recommendations in the Style & Muse workspace; users explicitly apply a recommendation.

## Guardrails
- The engine is deterministic and explainable; it does not call Gemini or any external service.
- Recommendations never silently replace the user's selected style.
- Channel Identity lock handling remains in the Muse Production Pack path.
- No promise of reach or virality; users review the recommendation before applying it.
- Muse remains a manual external handoff.

## Verification required
- Backend tests for programming, history, and unknown-topic fallback.
- Frontend production build.
- Clean source package and artifact upload.
- On-device UI, endpoint, and persistence smoke test remains pending.
