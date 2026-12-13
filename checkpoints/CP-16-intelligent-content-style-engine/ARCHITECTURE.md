# CP-16 — Intelligent Content Style Engine Architecture

Status: **PROPOSED — blueprint committed; implementation not yet started**

## 1. Product intent
Turn UCENG TECH STUDIO from a script generator into a context-aware content direction workspace. A production style is a coordinated, reusable specification for the story, visual language, subtitles, motion, audio direction, and publishing identity.

The system must not promise virality. It should improve editorial quality and production consistency through explicit creative rules, factual checks, retention review, and later feedback from real platform analytics.

## 2. External production boundary: Muse
Muse is used manually by the creator. UCENG TECH STUDIO does not claim an API integration or automatic control of Muse.

The application produces a **Muse Production Pack** containing approved narration text; scene-by-scene visual directions and timing; a compact global style brief; canvas/aspect-ratio and composition guidance; background, palette, typography and subtitle guidance; motion, transition, sound and music guidance; channel identity and branding rules; and a final copy-ready prompt/instruction block.

Important: these are production instructions, not proof that Muse supports or obeys every control. The UI and export must label instructions as guidance for the external tool. The creator reviews Muse output manually. Never represent subtitle rendering, font selection, exact canvas controls, audio mixing, or branding as programmatically enforced by UCENG unless a local renderer actually applies them.

## 3. Eight style dimensions
1. **Narrative** — genre, point of view, hook pattern, story structure, pacing, sentence rhythm, emotional intensity, information density, ending/payoff, factuality rules.
2. **Canvas & composition** — aspect ratio (9:16, 16:9, 1:1, 4:5), framing, safe zones, subject placement, text-safe areas, visual hierarchy.
3. **Background & atmosphere** — environment, texture, lighting, depth, ambience, visual density, realism/stylization.
4. **Subtitle & typography** — caption mode, font category, weight, case, size tier, alignment, position, line length, highlight behavior, outline/shadow, animation.
5. **Color & visual identity** — palette tokens, contrast, grading, saturation, temperature, consistency rules.
6. **Motion & transitions** — camera movement, scene movement, cut rhythm, transition family, motion graphics intensity.
7. **Audio identity** — voice direction (not a TTS provider), music mood/energy, ambience, SFX, ducking/mix guidance, silence and emphasis.
8. **Branding & publishing** — logo/watermark placement, intro/outro, recurring motifs, title/thumbnail direction, platform-specific delivery notes.

Each dimension supports inherit, auto, or an explicit value. A locked user/channel value is immutable during AI adaptation.

## 4. Three operating modes
- **Preset Style:** select a curated complete profile.
- **Custom Style:** edit any dimension while inheriting the rest.
- **AI Context Adaptation:** infer recommendations from topic, audience, content intent, platform, and selected narrative style. Show a change summary and require user approval before applying. Never silently overwrite locked values.

A hybrid narrative is a composition of two or more compatible narrative approaches with explicit primary/secondary weights and conflict resolution. Do not concatenate conflicting instructions blindly.

## 5. Channel Identity
A channel identity is a reusable, versioned profile separate from an individual video preset. It can define name/description and optional logo asset reference; primary/secondary/accent palette; typography family/categories; recurring subtitle treatment; watermark and safe placement; intro/outro direction; brand voice and words/visuals to avoid.

A project can select a channel identity and a video style. Channel identity values marked locked take precedence over conflicting video preset values. Users can unlock or override per project deliberately. Never store binary logo data in JSON; use an existing Media Library asset ID/reference.

## 6. Data architecture
- Store curated catalog definitions as version-controlled JSON files in backend/app/style_catalog/.
- Store user presets and channel identities in SQLite as JSON documents with stable IDs, timestamps, and schema versions.
- Additive migrations only. Existing generated_scripts, storyboards, media, render and publishing data must remain readable.
- Persist the chosen style snapshot on a generated script / production pack so later catalog edits do not silently change old projects.
- Use stable IDs (e.g. narrative.tech_documentary, visual.dark_tech, subtitle.kinetic_highlight) rather than display names as identifiers.
- Validate incoming profiles with strict Pydantic models, bounded strings/arrays, enumerated values where appropriate, and explicit schema versioning.

## 7. AI orchestration
Do not ask Gemini to invent a style profile from scratch on every request. Compose its prompt from a deterministic, validated preset/style snapshot; channel identity and lock rules; content brief, target audience, format and duration; research references and factual constraints; and output schema and quality rubric.

Gemini generates content and scene-specific adaptations within the supplied contract. The backend validates structured output and rejects incomplete or contradictory packs. A second editorial audit checks hook, narrative progression, retention risks, payoff, factual claims, and consistency with selected style. Scores are advisory editorial diagnostics, not a prediction of reach/views.

## 8. Muse Production Pack contract
The pack should be divided into explicit copy targets:
- narration_only: clean spoken text with no headings, scene labels, stage directions, or markdown.
- global_style_instructions: compact reusable style instructions.
- scene_directions: ordered scenes with narration range, visual direction, on-screen text, timing, and transition/audio notes.
- subtitle_spec: readable caption rules and sample treatment.
- canvas_spec: ratio, composition, safe-zone notes.
- branding_spec: channel identity and placement.
- muse_prompt: concise combined instructions for manual paste.
- limitations: instructions that require manual verification in Muse.

No instruction should tell Muse to display fake UI, fake source citations, or factual product screenshots unless supplied/verified assets are specified.

## 9. Compatibility and migration
- Keep the current tone field and existing script/storyboard/voice/media endpoints backward compatible.
- New style selection is optional until a saved style profile is selected.
- Existing scripts without style metadata remain valid and are labeled legacy/unassigned.
- Existing TTS (Edge TTS) and Whisper transcription are distinct features; do not replace or conflate them.
- Existing FFmpeg Video Factory currently renders one source video. This checkpoint does not claim multi-scene timeline rendering.

## 10. Privacy, cost and safety
- Never commit .env, Gemini credentials, local databases, generated private media, or provider tokens.
- No external provider other than the already configured Gemini path is introduced by this blueprint.
- Before any new paid service is proposed, disclose provider, pricing basis, estimated cost and ask for approval.
- Do not generate deceptive misinformation, fabricated sources, fake endorsements, or misleading clickbait. Flag uncertain claims for review.
- Use public-domain/licensed music or creator-supplied audio only; record source/licensing notes where relevant.

## 11. Proposed implementation stages
- CP-16: Architecture and data contract (this checkpoint).
- CP-17: Curated style catalog (100+ narrative styles plus visual/production profiles).
- CP-18: Profile persistence, CRUD and Channel Identity.
- CP-19: Context adaptation and AI Script Studio integration.
- CP-20: Storyboard + Muse Production Pack export.
- CP-21: Quality/retention audit and regression testing.

Each checkpoint requires backend tests, frontend production build, a clean source bundle, and explicit status/recovery notes before advancing.