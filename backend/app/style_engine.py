"""Context-aware content style catalog and manual Muse production-pack export."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(tags=["content-style"])
CATALOG_DIR = Path(__file__).resolve().parent / "style_catalog"


def _load_catalog(filename: str) -> dict[str, Any]:
    path = CATALOG_DIR / filename
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Katalog gaya tidak dapat dibaca: {filename}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("count"), int):
        raise RuntimeError(f"Format katalog tidak valid: {filename}")
    return data


def _by_id(items: list[dict[str, Any]], item_id: str, kind: str) -> dict[str, Any]:
    found = next((item for item in items if item.get("id") == item_id), None)
    if found is None:
        raise HTTPException(status_code=422, detail=f"{kind} tidak dikenal: {item_id}")
    return found


@router.get("/api/styles/catalog")
def get_style_catalog(category: str | None = None):
    catalog = _load_catalog("narrative_styles.id.json")
    if category:
        items = [item for item in catalog["styles"] if item.get("category") == category]
        return {**catalog, "styles": items, "count": len(items)}
    return catalog


@router.get("/api/styles/visual-profiles")
def get_visual_profiles():
    return _load_catalog("visual_profiles.id.json")


@router.get("/api/styles/presets")
def get_complete_presets():
    return _load_catalog("complete_presets.id.json")


class MuseScene(BaseModel):
    scene_number: int = Field(ge=1, le=30)
    duration_seconds: int = Field(ge=1, le=180)
    narration: str = Field(min_length=1, max_length=5000)
    visual_direction: str = Field(min_length=1, max_length=3000)
    on_screen_text: str = Field(default="", max_length=300)
    camera_motion: str = Field(default="controlled_motion", max_length=120)
    transition_out: str = Field(default="clean_cut", max_length=80)
    audio_notes: str = Field(default="Voice-over tetap dominan.", max_length=500)


class MusePackRequest(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    topic: str = Field(min_length=3, max_length=500)
    content_format: Literal["youtube_short", "facebook_reel", "youtube_long"]
    duration_seconds: int = Field(ge=15, le=1800)
    narration_only: str = Field(min_length=20, max_length=50000)
    narrative_style_id: str
    visual_profile_id: str
    scenes: list[MuseScene] = Field(min_length=1, max_length=30)
    channel_identity: dict[str, Any] | None = None


@router.post("/api/production/muse-pack")
def create_muse_pack(payload: MusePackRequest):
    narratives = _load_catalog("narrative_styles.id.json")["styles"]
    visuals = _load_catalog("visual_profiles.id.json")["profiles"]
    narrative = _by_id(narratives, payload.narrative_style_id, "Gaya narasi")
    visual = _by_id(visuals, payload.visual_profile_id, "Profil visual")

    if len(payload.narration_only.strip()) < 20:
        raise HTTPException(status_code=422, detail="Narasi terlalu pendek.")
    ordered_scenes = sorted(payload.scenes, key=lambda scene: scene.scene_number)
    if len({scene.scene_number for scene in ordered_scenes}) != len(ordered_scenes):
        raise HTTPException(status_code=422, detail="Nomor adegan tidak boleh duplikat.")
    scene_total = sum(scene.duration_seconds for scene in ordered_scenes)
    if scene_total > payload.duration_seconds * 1.35:
        raise HTTPException(status_code=422, detail="Total durasi storyboard terlalu jauh dari durasi target.")

    identity = payload.channel_identity or {}
    locked_fields = set(identity.get("locked_fields", []))
    palette = identity.get("palette", {})
    subtitle_rule = identity.get("subtitle_rule")
    # Channel identity wins over profile suggestions; the export explains any manual check.
    effective_visual = json.loads(json.dumps(visual))
    if "palette" in locked_fields and palette:
        effective_visual["color"]["palette"] = palette
    if "subtitle_rule" in locked_fields and subtitle_rule:
        effective_visual["subtitle"]["channel_rule"] = subtitle_rule

    canvas = effective_visual["canvas"]
    subtitle = effective_visual["subtitle"]
    global_instructions = (
        f"Topik: {payload.topic}. Format: {payload.content_format}. "
        f"Gaya narasi: {narrative['name']}. {narrative['description']} "
        f"Aturan pembuka: {narrative['writing_rules']['opening']} "
        f"Struktur: {narrative['writing_rules']['story_structure']}. "
        f"Ritme: {narrative['writing_rules']['sentence_rhythm']}. "
        f"Profil visual: {visual['name']}. Lingkungan: {effective_visual['background']['environment']}. "
        f"Color grading: {effective_visual['color']['grading']}; palet: {effective_visual['color'].get('palette', 'default')}. "
        f"Gerak kamera: {', '.join(effective_visual['motion']['camera'])}. "
        "Jaga konsistensi objek, lokasi, pencahayaan, dan palet antarscene."
    )
    scene_blocks = []
    for scene in ordered_scenes:
        scene_blocks.append(
            f"SCENE {scene.scene_number} ({scene.duration_seconds}s)\n"
            f"NARASI: {scene.narration}\n"
            f"VISUAL: {scene.visual_direction}\n"
            f"TEKS LAYAR: {scene.on_screen_text or 'Tidak perlu teks tambahan'}\n"
            f"KAMERA: {scene.camera_motion}\n"
            f"TRANSISI: {scene.transition_out}\n"
            f"AUDIO: {scene.audio_notes}"
        )
    muse_prompt = (
        "Buat video faceless berdasarkan narasi dan arahan adegan berikut. "
        "Jangan mengubah kata-kata narasi, jangan menambah fakta, dan jangan menghilangkan bagian narasi. "
        "Ikuti urutan adegan dan pertahankan kesinambungan visual.\n\n"
        f"ARAHAN GLOBAL\n{global_instructions}\n\n"
        f"KANVAS: rasio {canvas['aspect_ratio']}; komposisi {canvas['composition']}; safe zone {canvas['safe_zone']}.\n"
        f"SUBTITLE: mode {subtitle['mode']}; font {subtitle['font']}; warna {subtitle['color']}; "
        f"highlight {subtitle['highlight']}; posisi {subtitle['position']}; maksimal {subtitle['max_lines']} baris.\n"
        f"SCENE-BY-SCENE\n\n" + "\n\n".join(scene_blocks)
    )
    return {
        "schema_version": 1,
        "title": payload.title,
        "topic": payload.topic,
        "content_format": payload.content_format,
        "duration_target_seconds": payload.duration_seconds,
        "storyboard_duration_seconds": scene_total,
        "narrative_style": {"id": narrative["id"], "name": narrative["name"]},
        "visual_profile": {"id": visual["id"], "name": visual["name"]},
        "channel_identity_snapshot": identity,
        "narration_only": payload.narration_only.strip(),
        "global_style_instructions": global_instructions,
        "canvas_spec": canvas,
        "subtitle_spec": subtitle,
        "color_spec": effective_visual.get("color", {}),
        "branding_spec": effective_visual.get("branding", {}),
        "scene_directions": [scene.model_dump() for scene in ordered_scenes],
        "muse_prompt": muse_prompt,
        "limitations": [
            "Muse dipakai secara manual; endpoint ini hanya menyiapkan production pack, bukan mengirim job ke Muse.",
            "Periksa apakah Muse benar-benar menerapkan rasio kanvas, font, subtitle, transisi, watermark, dan audio yang diminta.",
            "Periksa sinkronisasi narasi, ejaan subtitle, kesinambungan visual, serta hak penggunaan aset sebelum ekspor.",
            "Gaya dan struktur meningkatkan konsistensi editorial, bukan menjamin konten viral."
        ],
    }
