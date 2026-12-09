# CP-16 — Style Data Contract

Status: **PROPOSED — schema for implementation review**

All JSON documents use UTF-8 and schema_version: 1. IDs are stable machine identifiers; labels and descriptions are localizable display text. Unknown fields must be rejected at API boundaries unless a future version explicitly allows extensions.

## 1. Style profile
~~~json
{
  "schema_version": 1,
  "id": "preset.ai_tech_cinematic",
  "name": "AI Tech Cinematic",
  "description": "Dokumenter teknologi futuristik yang tetap faktual.",
  "category_ids": [
    "technology_ai",
    "documentary"
  ],
  "narrative": {
    "primary_style_id": "narrative.tech_documentary",
    "secondary_style_ids": [
      "narrative.cinematic_storytelling"
    ],
    "blend": {
      "primary": 0.7,
      "secondary": 0.3
    },
    "language": "id-ID",
    "tone": [
      "professional",
      "curious"
    ],
    "pacing": "measured",
    "hook_pattern": "curiosity_with_fact",
    "story_structure": "question_context_reveal_payoff",
    "emotional_intensity": "medium",
    "factuality": "evidence_first"
  },
  "canvas": {
    "aspect_ratio": "9:16",
    "composition": "center_subject",
    "safe_zone": "platform_safe",
    "text_safe_area": "lower_middle"
  },
  "background": {
    "environment": "futuristic_technology",
    "lighting": "controlled_cinematic",
    "texture": "subtle_digital",
    "realism": "photorealistic",
    "visual_density": "medium"
  },
  "subtitle": {
    "mode": "phrase_highlight",
    "font_category": "modern_sans",
    "weight": "bold",
    "case": "sentence",
    "position": "lower_safe",
    "max_lines": 2,
    "highlight": "accent_keyword",
    "outline": "soft_dark",
    "animation": "subtle_pop"
  },
  "color": {
    "palette_id": "palette.navy_electric_blue",
    "contrast": "high",
    "saturation": "moderate",
    "temperature": "cool"
  },
  "motion": {
    "camera": [
      "slow_push_in",
      "controlled_pan"
    ],
    "cut_rhythm": "moderate",
    "transitions": [
      "clean_cut",
      "short_dissolve"
    ],
    "motion_graphics": "restrained"
  },
  "audio": {
    "voice_direction": "clear_confident_indonesian",
    "music_mood": "ambient_electronic",
    "music_energy": "low_to_medium",
    "sound_effects": "selective",
    "mix_notes": "voice remains clearly dominant"
  },
  "branding": {
    "channel_identity_id": null,
    "watermark": "optional",
    "intro_outro": "minimal",
    "thumbnail_direction": "single_subject_high_contrast"
  },
  "locks": [
    "canvas.aspect_ratio",
    "color.palette_id"
  ],
  "created_by": "system"
}
~~~

## 2. Channel identity
~~~json
{
  "schema_version": 1,
  "id": "channel.uceng_tech",
  "name": "UCENG TECH",
  "description": "Identitas kanal teknologi dan AI.",
  "brand_voice": [
    "curious",
    "practical",
    "clear"
  ],
  "palette": {
    "primary": "#0B1220",
    "secondary": "#15243A",
    "accent": "#00D9FF",
    "text": "#F4F7FB"
  },
  "typography": {
    "heading": "modern_sans",
    "body": "modern_sans",
    "caption": "modern_sans"
  },
  "subtitle_rule": "white_text_with_accent_keyword",
  "watermark_asset_id": null,
  "watermark_placement": "top_right_safe",
  "intro_outro_direction": "short_minimal_tech_ident",
  "locked_fields": [
    "palette",
    "typography",
    "subtitle_rule"
  ]
}
~~~

## 3. Context adaptation request
~~~json
{
  "topic": "Bagaimana AI membuat aplikasi?",
  "audience": "pengguna teknologi pemula",
  "content_intent": "explain",
  "content_format": "youtube_short",
  "duration_seconds": 60,
  "language": "id-ID",
  "style_profile_id": "preset.ai_tech_cinematic",
  "channel_identity_id": "channel.uceng_tech",
  "locked_fields": [
    "canvas.aspect_ratio",
    "color.palette_id",
    "branding.watermark_placement"
  ]
}
~~~

The adaptation response must include a complete proposed profile snapshot; concise reasoning_summary; changed_fields with old/new values and reason; preserved_locked_fields; warnings for incompatible or unsupported controls; and requires_user_approval: true. The server must enforce locks after parsing the model response. Do not trust model-generated lock compliance.

## 4. Muse Production Pack
~~~json
{
  "schema_version": 1,
  "script_id": 123,
  "style_profile_snapshot": {},
  "channel_identity_snapshot": {},
  "narration_only": "Narasi bersih yang siap ditempel.",
  "global_style_instructions": "Arahan visual global ...",
  "canvas_spec": {},
  "subtitle_spec": {},
  "branding_spec": {},
  "scene_directions": [
    {
      "scene_number": 1,
      "duration_seconds": 7,
      "narration": "Potongan narasi adegan.",
      "visual_direction": "Arahan visual yang relevan.",
      "on_screen_text": "Teks singkat",
      "camera_motion": "slow_push_in",
      "transition_out": "clean_cut",
      "audio_notes": "Ambient tipis; narasi tetap dominan."
    }
  ],
  "muse_prompt": "Instruksi gabungan untuk ditempel secara manual ke Muse.",
  "limitations": [
    "Periksa apakah Muse mendukung rasio dan subtitle yang diminta.",
    "Pastikan hasil akhir, watermark, font, dan audio sesuai sebelum ekspor."
  ]
}
~~~

## 5. Persistence model (proposed)
- style_profiles(id TEXT PRIMARY KEY, name TEXT, category TEXT, schema_version INTEGER, profile_json TEXT, is_system INTEGER, created_at TEXT, updated_at TEXT)
- channel_identities(id TEXT PRIMARY KEY, name TEXT, schema_version INTEGER, identity_json TEXT, created_at TEXT, updated_at TEXT)
- script_style_snapshots(id INTEGER PRIMARY KEY, script_id INTEGER NOT NULL, style_profile_id TEXT, channel_identity_id TEXT, snapshot_json TEXT NOT NULL, created_at TEXT)

Do not alter existing script columns destructively. Add foreign keys only after confirming current SQLite connection configuration and migration strategy. Snapshot references should tolerate a deleted/renamed profile by retaining the JSON copy.

## 6. Validation invariants
- Aspect ratio must be one of the supported enumerated values.
- Hex palette values must be valid six-digit colors.
- Subtitle max lines must be bounded (1–3); scene count and duration remain bounded by existing API rules.
- A style profile cannot silently override locked channel identity fields.
- Hybrid weights must be positive and normalized to 1.0; primary style is required.
- Muse pack narration must not contain scene headings or production directions.
- Unsupported Muse controls must be identified as guidance/limitations, not guaranteed output properties.
- All saved snapshots are immutable from the perspective of existing script records.