"""Context-aware content style catalog and manual Muse production-pack export."""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .database import database_connection
from .content_intent import detect_content_mode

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
    duration_seconds: int = Field(ge=1, le=300)
    narration: str = Field(default='', max_length=5000)
    dialogue_turns: list[dict[str, Any]] = Field(default_factory=list, max_length=80)
    character_actions: str = Field(default='', max_length=3000)
    visual_direction: str = Field(min_length=1, max_length=3000)
    on_screen_text: str = Field(default="", max_length=300)
    camera_motion: str = Field(default="controlled_motion", max_length=120)
    transition_out: str = Field(default="clean_cut", max_length=80)
    audio_notes: str = Field(default="Dialog atau voice-over mengikuti jenis konten; musik dan ambience mendukung adegan.", max_length=500)
    character_profiles: list[dict[str, Any]] = Field(default_factory=list, max_length=30)
    location_continuity: dict[str, Any] = Field(default_factory=dict)
    costume_props: list[dict[str, Any]] = Field(default_factory=list, max_length=40)
    shot_list: list[dict[str, Any]] = Field(default_factory=list, max_length=80)


class MusePackRequest(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    topic: str = Field(min_length=3, max_length=500)
    content_format: Literal["youtube_short", "facebook_reel", "youtube_long"]
    duration_seconds: int = Field(ge=15, le=1800)
    narration_only: str = Field(default='', max_length=50000)
    content_mode: Literal['auto', 'documentary_analysis', 'fictional_screenplay', 'faceless_narrative'] = 'auto'
    narrative_style_id: str
    visual_profile_id: str
    scenes: list[MuseScene] = Field(min_length=1, max_length=30)
    channel_identity: dict[str, Any] | None = None



class VisualAssetItemInput(BaseModel):
    asset_id: str = Field(min_length=1, max_length=120)
    scene_number: int = Field(ge=1, le=30)
    asset_type: str = Field(min_length=2, max_length=60)
    priority: Literal["high", "medium", "low"] = "medium"
    reason: str = Field(min_length=1, max_length=2000)
    subject_brief: str = Field(min_length=1, max_length=3000)
    generation_or_capture_prompt: str = Field(min_length=1, max_length=6000)
    continuity_group: str = Field(min_length=1, max_length=120)
    continuity_requirements: str = Field(min_length=1, max_length=2000)
    verification_requirements: str = Field(min_length=1, max_length=2000)


class VisualAssetPlanSaveRequest(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    topic: str = Field(min_length=3, max_length=500)
    content_format: Literal["youtube_short", "facebook_reel", "youtube_long"]
    assets: list[VisualAssetItemInput] = Field(min_length=1, max_length=100)


class VisualAssetItemUpdate(BaseModel):
    status: Literal["planned", "sourced", "created", "verified", "rejected"]
    source_reference: str = Field(default="", max_length=2000)
    license_notes: str = Field(default="", max_length=2000)
    verification_notes: str = Field(default="", max_length=2000)


@router.post("/api/production/visual-assets/plans", status_code=201)
def save_visual_asset_plan(payload: VisualAssetPlanSaveRequest):
    with database_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO visual_asset_plans (title, topic, content_format) VALUES (?, ?, ?)",
            (payload.title, payload.topic, payload.content_format),
        )
        plan_id = cursor.lastrowid
        for asset in payload.assets:
            conn.execute(
                """INSERT INTO visual_asset_items (
                    plan_id, asset_id, scene_number, asset_type, priority, reason,
                    subject_brief, generation_or_capture_prompt, continuity_group,
                    continuity_requirements, verification_requirements
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (plan_id, asset.asset_id, asset.scene_number, asset.asset_type, asset.priority,
                 asset.reason, asset.subject_brief, asset.generation_or_capture_prompt,
                 asset.continuity_group, asset.continuity_requirements, asset.verification_requirements),
            )
        rows = conn.execute("SELECT * FROM visual_asset_items WHERE plan_id = ? ORDER BY scene_number, id", (plan_id,)).fetchall()
        plan = conn.execute("SELECT * FROM visual_asset_plans WHERE id = ?", (plan_id,)).fetchone()
    return {"plan": dict(plan), "items": [dict(row) for row in rows]}


@router.get("/api/production/visual-assets/plans")
def list_visual_asset_plans():
    with database_connection() as conn:
        rows = conn.execute(
            """SELECT p.*, COUNT(i.id) AS asset_count,
                SUM(CASE WHEN i.status = 'verified' THEN 1 ELSE 0 END) AS verified_count
                FROM visual_asset_plans p LEFT JOIN visual_asset_items i ON i.plan_id = p.id
                GROUP BY p.id ORDER BY p.id DESC"""
        ).fetchall()
    return {"items": [dict(row) for row in rows]}


@router.get("/api/production/visual-assets/plans/{plan_id}")
def get_visual_asset_plan(plan_id: int):
    with database_connection() as conn:
        plan = conn.execute("SELECT * FROM visual_asset_plans WHERE id = ?", (plan_id,)).fetchone()
        if not plan:
            raise HTTPException(status_code=404, detail="Rencana aset tidak ditemukan.")
        items = conn.execute(
            "SELECT * FROM visual_asset_items WHERE plan_id = ? ORDER BY scene_number, id", (plan_id,)
        ).fetchall()
    return {"plan": dict(plan), "items": [dict(row) for row in items]}


@router.patch("/api/production/visual-assets/items/{item_id}")
def update_visual_asset_item(item_id: int, payload: VisualAssetItemUpdate):
    if payload.status == "verified" and (not payload.source_reference.strip() or not payload.verification_notes.strip()):
        raise HTTPException(status_code=422, detail="Aset hanya dapat diverifikasi jika referensi sumber/file dan catatan verifikasi diisi.")
    with database_connection() as conn:
        cursor = conn.execute(
            """UPDATE visual_asset_items SET status = ?, source_reference = ?, license_notes = ?,
                verification_notes = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?""",
            (payload.status, payload.source_reference.strip(), payload.license_notes.strip(),
             payload.verification_notes.strip(), item_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Aset tidak ditemukan.")
        row = conn.execute("SELECT * FROM visual_asset_items WHERE id = ?", (item_id,)).fetchone()
    return dict(row)



# CP-20: deterministic scene-level direction; no external image/video generation.
def _clean_text(value: Any, limit: int = 500) -> str:
    return " ".join(str(value or "").split())[:limit]


def _screenplay_bibles(scenes: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate supplied screenplay facts and flag conflicts instead of silently choosing."""
    characters: dict[str, dict[str, Any]] = {}
    locations: dict[str, dict[str, Any]] = {}
    costumes: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []
    previous_location_id = ""
    previous_costumes: dict[str, tuple[str, str]] = {}
    prop_ledger: dict[str, dict[str, Any]] = {}
    # Character IDs and display names are aliases for one canonical character.
    character_aliases: dict[str, str] = {}
    for scene in scenes:
        number = scene.get("scene_number", 0)
        for item in scene.get("character_profiles", []) if isinstance(scene.get("character_profiles"), list) else []:
            if not isinstance(item, dict):
                continue
            name = _clean_text(item.get("name") or item.get("character"), 100)
            if not name:
                continue
            character_id = _clean_text(item.get("character_id"), 100).casefold()
            name_key = name.casefold()
            key = next((character_aliases[alias] for alias in (character_id, name_key) if alias and alias in character_aliases), name_key or character_id)
            for alias in (character_id, name_key):
                if alias:
                    character_aliases[alias] = key
            profile_fields = {
                "role": _clean_text(item.get("role"), 240),
                "appearance": _clean_text(item.get("appearance"), 500),
                "voice_and_performance": _clean_text(item.get("voice_and_performance"), 400),
                "distinctive_details": _clean_text(item.get("distinctive_details"), 400),
            }
            if key not in characters:
                characters[key] = {"name": name, **profile_fields, "source_scenes": []}
            else:
                for field, value in profile_fields.items():
                    existing = characters[key].get(field, "")
                    if existing and value and existing.casefold() != value.casefold():
                        warnings.append(f"Kontinuitas karakter {name}: field {field} berbeda pada Scene {number}; periksa apakah perubahan memang disengaja.")
                    elif value and not existing:
                        characters[key][field] = value
            characters[key]["source_scenes"].append(number)
        for turn in scene.get("dialogue_turns", []):
            name = _clean_text(turn.get("speaker"), 100) if isinstance(turn, dict) else ""
            if name:
                key = character_aliases.get(name.casefold(), name.casefold())
                character_aliases.setdefault(name.casefold(), key)
                characters.setdefault(key, {
                    "name": name, "role": "Karakter dialog; peran belum dirinci.",
                    "appearance": "Belum ditetapkan; perlu dikunci sebelum pembuatan aset.",
                    "voice_and_performance": "Ikuti delivery dialog tiap adegan; jangan mengubah identitas suara.",
                    "distinctive_details": "Belum ditetapkan.", "source_scenes": [],
                })
                if number not in characters[key]["source_scenes"]:
                    characters[key]["source_scenes"].append(number)
        loc = scene.get("location_continuity") if isinstance(scene.get("location_continuity"), dict) else {}
        loc_name = _clean_text(loc.get("name") or loc.get("location_name"), 180)
        loc_key = _clean_text(loc.get("location_id") or loc_name or f"scene-{number}-location", 180).casefold()
        loc_fields = {
            "name": loc_name or f"Lokasi Scene {number} — belum dikunci",
            "interior_exterior": _clean_text(loc.get("interior_exterior"), 80) or "Belum ditetapkan",
            "time_and_weather": _clean_text(loc.get("time_and_weather"), 180) or "Belum ditetapkan",
            "set_details": _clean_text(loc.get("set_details"), 500) or "Belum ditetapkan; jangan mengarang detail yang mengubah kontinuitas.",
            "lighting": _clean_text(loc.get("lighting"), 300) or "Ikuti arahan cahaya scene; detail global belum dikunci.",
        }
        if loc_key not in locations:
            locations[loc_key] = {"location_id": loc_key, **loc_fields, "source_scenes": []}
        else:
            # Time, weather, and lighting may evolve within the same physical set.
            # Only flag a changed physical layout or interior/exterior classification.
            for field in ("interior_exterior", "set_details"):
                value = loc_fields.get(field, "")
                existing = locations[loc_key].get(field, "")
                unspecified = ("belum ditetapkan", "tidak disebutkan", "unknown", "n/a")
                if (existing and value and not any(token in existing.casefold() for token in unspecified)
                        and not any(token in value.casefold() for token in unspecified)
                        and existing.casefold() != value.casefold()):
                    warnings.append(f"Kontinuitas lokasi {loc_fields['name']}: detail fisik {field} berubah pada Scene {number} dengan location_id sama.")
        locations[loc_key]["source_scenes"].append(number)
        if previous_location_id and previous_location_id != loc_key and not _clean_text(loc.get("transition_from_previous") or loc.get("transition_reason"), 300):
            warnings.append(f"Perpindahan lokasi sebelum Scene {number} belum memiliki transisi/alasan cerita yang eksplisit.")
        previous_location_id = loc_key
        for item in scene.get("costume_props", []) if isinstance(scene.get("costume_props"), list) else []:
            if not isinstance(item, dict):
                continue
            character = _clean_text(item.get("character") or item.get("character_name"), 100)
            if not character:
                continue
            key = character.casefold()
            costume = _clean_text(item.get("costume"), 500)
            props = _clean_text(item.get("props"), 500)
            notes = _clean_text(item.get("continuity_notes"), 500)
            costumes.setdefault(key, {"character": character, "costume": costume or "Belum ditetapkan.", "props": props or "Belum ditetapkan.", "continuity_notes": notes, "scene_details": []})
            costumes[key]["scene_details"].append({"scene_number": number, "costume": costume or "Tidak disebutkan", "props": props or "Tidak disebutkan", "continuity_notes": notes})
            previous = previous_costumes.get(key)
            unspecified = ("", "tidak disebutkan", "belum ditetapkan", "tidak ada", "none", "n/a")
            changed = bool(previous) and any(
                old_value.casefold() not in unspecified and new_value.casefold() not in unspecified
                and old_value.casefold() != new_value.casefold()
                for old_value, new_value in zip(previous, (costume, props))
            )
            if changed and not notes:
                warnings.append(f"Kostum/properti {character} berubah pada Scene {number} tanpa catatan perubahan kontinuitas.")
            # An omitted field is unknown, not proof that an item vanished.
            previous_costumes[key] = tuple(
                new_value if new_value.casefold() not in unspecified else old_value
                for old_value, new_value in zip(previous or ("", ""), (costume, props))
            )

            # Track explicitly structured props separately from free-text legacy notes.
            structured_props = item.get("prop_items", [])
            if isinstance(structured_props, list):
                for prop in structured_props:
                    if not isinstance(prop, dict):
                        continue
                    prop_name = _clean_text(prop.get("name") or prop.get("prop_name"), 160)
                    prop_id = _clean_text(prop.get("prop_id") or prop_name, 160).casefold()
                    if not prop_id:
                        continue
                    entry = prop_ledger.setdefault(prop_id, {
                        "prop_id": prop_id, "name": prop_name or prop_id, "owner": "",
                        "scene_details": [],
                    })
                    owner = _clean_text(prop.get("owner") or prop.get("original_owner"), 100)
                    custody = _clean_text(prop.get("custody") or prop.get("held_by"), 100)
                    placement = _clean_text(prop.get("placement") or prop.get("location"), 180)
                    state = _clean_text(prop.get("state") or prop.get("condition"), 180)
                    action = _clean_text(prop.get("action"), 240)
                    prop_notes = _clean_text(prop.get("continuity_notes") or notes, 500)
                    if owner and not entry["owner"]:
                        entry["owner"] = owner
                    prior_details = entry["scene_details"]
                    prior_custody = next((detail.get("custody") for detail in reversed(prior_details) if detail.get("custody")), "")
                    entry["scene_details"].append({
                        "scene_number": number, "character": character, "owner": owner,
                        "custody": custody, "placement": placement, "state": state,
                        "action": action, "continuity_notes": prop_notes,
                    })
                    if prior_custody and custody and prior_custody.casefold() != custody.casefold() and not prop_notes:
                        warnings.append(f"Penguasaan properti {entry['name']} berubah dari {prior_custody} ke {custody} pada Scene {number} tanpa catatan serah-terima.")
    for group in (characters, locations):
        for item in group.values():
            item["source_scenes"] = sorted(set(item["source_scenes"]))
    return {
        "character_bible": list(characters.values()),
        "location_bible": list(locations.values()),
        "costume_prop_bible": list(costumes.values()),
        "prop_continuity_ledger": list(prop_ledger.values()),
        "continuity_warnings": list(dict.fromkeys(warnings)),
    }


def _readable_scene_actions(value: Any) -> str:
    """Render structured blocking as production prose instead of Python repr."""
    parsed = value
    if isinstance(value, str):
        raw = value.strip()
        if raw.startswith(("[", "{")):
            try:
                parsed = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                try:
                    parsed = ast.literal_eval(raw)
                except (ValueError, SyntaxError):
                    parsed = value
    if isinstance(parsed, dict):
        parsed = [parsed]
    if isinstance(parsed, list):
        rendered = []
        for item in parsed:
            if not isinstance(item, dict):
                text = _clean_text(item, 500)
                if text:
                    rendered.append(text)
                continue
            character = _clean_text(item.get("character") or item.get("character_id") or item.get("name"), 100)
            details = []
            for key, label in (("blocking", "aksi"), ("expression", "ekspresi"), ("reaction", "reaksi")):
                text = _clean_text(item.get(key), 350)
                if text:
                    details.append(f"{label}: {text}")
            if details:
                rendered.append((character + " — " if character else "") + "; ".join(details))
        return " ".join(rendered)[:1800]
    return _clean_text(parsed, 1800)


def _default_dialogue_shot_list(scene: dict[str, Any]) -> list[dict[str, str]]:
    turns = [turn for turn in scene.get("dialogue_turns", []) if isinstance(turn, dict) and _clean_text(turn.get("speaker"), 100)]
    speakers = list(dict.fromkeys(_clean_text(turn.get("speaker"), 100) for turn in turns))
    if len(speakers) <= 1:
        subject = speakers[0] if speakers else "karakter utama"
        shots = [{"shot": "single_character_master", "framing": "medium-wide single", "subject": subject,
                  "purpose": f"Bangun ruang dan posisi {subject}; jangan menampilkan lawan bicara yang tidak ada dalam adegan."}]
        if turns:
            shots.append({"shot": "speaker_close_up", "framing": "medium close-up / close-up", "subject": subject,
                          "purpose": f"Tangkap dialog {subject} sebagai ucapan langsung; gunakan detail ekspresi dan jeda."})
        else:
            shots.append({"shot": "action_detail_insert", "framing": "detail insert lalu medium reaction", "subject": subject,
                          "purpose": "Perlihatkan aksi penting, objek pemicu, lalu reaksi karakter."})
        return shots
    shots = [{"shot": "master_two_shot", "framing": "wide two-shot", "purpose": "Establish posisi, jarak, dan geografi karakter yang benar-benar hadir."}]
    for index, turn in enumerate(turns):
        speaker = _clean_text(turn.get("speaker"), 100)
        next_speaker = _clean_text(turns[index + 1].get("speaker"), 100) if index + 1 < len(turns) else ""
        listener = next_speaker if next_speaker and next_speaker != speaker else next((name for name in speakers if name != speaker), "lawan bicara")
        shots.append({"shot": "speaker_ots_or_close_up", "framing": "over-the-shoulder / medium close-up", "subject": speaker,
                      "purpose": f"Tangkap dialog dan ekspresi {speaker}; pertahankan eyeline."})
        shots.append({"shot": "listener_reaction", "framing": "reaction close-up", "subject": listener,
                      "purpose": f"Tahan reaksi {listener} setelah mendengar dialog; jangan potong sebelum emosi terbaca."})
    return shots


def _has_any_term(source: str, terms: tuple[str, ...]) -> bool:
    """Match whole words/phrases so e.g. 'menunjukkan' does not match 'menu'."""
    return any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", source, flags=re.IGNORECASE) for term in terms)



def _direct_scene(scene: dict[str, Any], profile: dict[str, Any], index: int, total: int, content_mode: str = 'faceless_narrative', topic: str = '') -> dict[str, Any]:
    source = f"{scene.get('narration', '')} {scene.get('visual_direction', '')} {scene.get('character_actions', '')}".lower()
    film_topic = _has_any_term((topic or '').lower(), ('drakor', 'drama korea', 'k-drama', 'the glory', 'film drama', 'serial korea'))
    if content_mode == 'fictional_screenplay':
        visual_kind = 'original_cinematic_fictional_scene'
        shot = 'cinematic_master_shot_and_dialogue_coverage'
        speakers = list(dict.fromkeys(_clean_text(turn.get("speaker"), 100) for turn in scene.get("dialogue_turns", []) if isinstance(turn, dict) and _clean_text(turn.get("speaker"), 100)))
        cast = [item for item in scene.get("character_profiles", []) if isinstance(item, dict) and _clean_text(item.get("name"), 100)]
        # Scene dialogue turns are the strongest signal of active speaking roles.
        # A global/canonical cast list must not invent an on-screen listener in a solo scene.
        has_multiple_characters = len(speakers) > 1 if scene.get("dialogue_turns") else len(cast) > 1
        composition = ('Karakter yang hadir saling berinteraksi; two-shot, over-shoulder, shot-reverse-shot, reaksi pendengar, dan ruang subtitle.' if has_multiple_characters else 'Adegan berfokus pada satu karakter; gunakan single, close-up ekspresif, detail insert, dan ruang subtitle. Jangan menciptakan lawan bicara atau reaksi karakter yang tidak hadir.')
        movement = ('motivated cinematic dolly; cut to listening character on responses' if has_multiple_characters else 'restrained motivated push-in; hold on the solo character and meaningful reaction details')
    elif film_topic or _has_any_term(source, ("drakor", "drama korea", "k-drama", "serial korea", "the glory", "film drama")):
        visual_kind = "cinematic_film_or_licensed_drama_footage"
        shot = "cinematic_establishing_and_character_coverage"
        composition = "Gunakan cuplikan/still resmi yang haknya tersedia atau B-roll sinematik relevan; bila memakai rekonstruksi, tandai sebagai ilustrasi. Jangan mengubah adegan menjadi screen recording atau infografik."
        movement = "cinematic slow pan, restrained dolly, and expressive character close-ups"
    elif _has_any_term(source, ("bahaya", "risiko", "ancaman", "penipuan", "privasi", "keamanan", "bukti")):
        visual_kind = "verifiable_evidence_and_contextual_b_roll"
        shot = "detail_insert_then_context"
        composition = "Fokus pada bukti atau objek relevan; hindari visual sensasional yang tidak didukung fakta."
        movement = "measured dolly-in; hold on evidence long enough to read"
    elif _has_any_term(source, ("kode", "coding", "python", "pemrograman", "programming", "program", "terminal", "aplikasi", "klik", "menu", "pengaturan")):
        visual_kind = "screen_recording_or_authentic_software_ui"
        shot = "screen_capture_closeup"
        composition = "UI utama memenuhi frame; sorot hanya kontrol yang sedang dijelaskan; sembunyikan data pribadi."
        movement = "cursor-led focus; gentle digital zoom only on the relevant control"
    elif _has_any_term(source, ("data", "angka", "persen", "persentase", "grafik", "statistik", "perbandingan", "pertumbuhan", "jumlah")):
        visual_kind = "evidence_based_chart_or_infographic"
        shot = "graphic_full_frame"
        composition = "Satu grafik atau angka utama; label ringkas, sumber dan periode terlihat bila tersedia."
        movement = "progressive chart reveal; no decorative camera shake"
    elif _has_any_term(source, ("sejarah", "penemuan", "abad", "arsip sejarah", "peristiwa historis")):
        visual_kind = "period_appropriate_archive_or_reconstruction"
        shot = "establishing_then_detail"
        composition = "Mulai dengan konteks tempat/periode, lanjut detail artefak; jangan tampilkan rekonstruksi sebagai arsip asli."
        movement = "slow documentary pan or restrained push-in"
    elif _has_any_term(source, ("drakor", "drama korea", "film", "adegan", "tokoh", "karakter", "dialog", "romantis", "romansa", "perpisahan", "keluarga", "cinta")):
        visual_kind = "original_cinematic_fictional_scene"
        shot = "cinematic_wide_to_character_closeup"
        composition = "Bangun adegan fiksi dengan blocking karakter, ekspresi, dan latar yang mendukung emosi; jaga ruang subtitle tanpa mengubah komposisi menjadi infografik."
        movement = "motivated slow dolly, restrained tracking, or emotional close-up; match movement to the scene"
    else:
        visual_kind = "contextual_realistic_b_roll_or_explanatory_graphic"
        shot = "medium_contextual_shot"
        composition = "Satu subjek utama, latar relevan, ruang negatif untuk subtitle; hindari elemen dekoratif yang tidak terkait."
        movement = "subtle push-in or slow lateral movement"

    camera_pool = profile.get("motion", {}).get("camera", ["slow", "push", "in"])
    camera = scene.get("camera_motion") or "controlled_motion"
    if camera == "controlled_motion":
        camera = ", ".join(str(item) for item in camera_pool[:3])
    transitions = profile.get("motion", {}).get("transitions", ["clean_cut"])
    transition = scene.get("transition_out") or "clean_cut"
    if transition == "clean_cut" and index < total - 1 and len(transitions) > 1:
        transition = "clean_cut"
    environment = profile.get("background", {}).get("environment", "contextual_environment")
    lighting = profile.get("background", {}).get("lighting", "natural_context_matched")
    density = profile.get("background", {}).get("density", "medium")
    shot_list = scene.get("shot_list") if isinstance(scene.get("shot_list"), list) and scene.get("shot_list") else []
    if content_mode == "fictional_screenplay":
        generated_coverage = _default_dialogue_shot_list(scene)
        # Keep authored shots, but always append per-turn dialogue/reaction coverage.
        if shot_list:
            generated_coverage = [item for item in generated_coverage if item.get("shot") != "master_two_shot"]
        existing = {(item.get("shot"), item.get("subject"), item.get("purpose")) for item in shot_list if isinstance(item, dict)}
        shot_list = shot_list + [item for item in generated_coverage
                                 if (item.get("shot"), item.get("subject"), item.get("purpose")) not in existing]
    return {
        **scene,
        "shot_list": shot_list,
        "visual_kind": visual_kind,
        "shot_type": shot,
        "composition": composition,
        "camera_direction": movement,
        "camera_profile": camera,
        "environment": environment,
        "lighting": lighting,
        "visual_density": density,
        "transition_out": transition,
        "subtitle_safe_area": profile.get("subtitle", {}).get("position", "lower_safe"),
        "continuity": "Pertahankan identitas subjek, properti, lokasi, arah cahaya, dan palet dari adegan sebelumnya.",
        "generation_note": "Arahan produksi tekstual; bukan aset visual yang sudah dibuat. Verifikasi UI, arsip, angka, dan hak penggunaan aset.",
    }



# CP-21: deterministic visual asset planning for manual production handoff.
def _direct_asset_brief(scene: dict[str, Any], index: int, content_mode: str = 'faceless_narrative', topic: str = '') -> dict[str, Any]:
    source = f"{scene.get('narration', '')} {scene.get('visual_direction', '')} {scene.get('character_actions', '')}".lower()
    film_topic = _has_any_term((topic or '').lower(), ('drakor', 'drama korea', 'k-drama', 'the glory', 'film drama', 'serial korea'))
    software = content_mode != "fictional_screenplay" and not film_topic and _has_any_term(source, ("kode", "coding", "python", "pemrograman", "programming", "program", "terminal", "aplikasi", "klik", "menu", "pengaturan", "website", "dashboard", "android", "software"))
    data = _has_any_term(source, ("data", "angka", "persen", "persentase", "grafik", "statistik", "perbandingan", "pertumbuhan", "jumlah"))
    history = _has_any_term(source, ("sejarah", "penemuan", "abad", "arsip sejarah", "peristiwa historis"))
    risk = _has_any_term(source, ("bahaya", "risiko", "ancaman", "penipuan", "privasi", "keamanan", "bukti", "serangan", "kebocoran"))
    explicit_visual = _has_any_term(source, ("diagram", "alur", "arsitektur", "proses", "mekanisme", "cara kerja"))
    if content_mode == "fictional_screenplay":
        asset_type = "ai_image"
        reason = "Screenplay membutuhkan pemeran fiksi dan adegan interaksi/dialog, bukan dokumentasi atau UI."
        brief = "Buat still sinematik dengan pemeran fiksi konsisten; prioritaskan interaksi dua karakter, ekspresi pembicara dan pendengar, blocking, lokasi, serta kostum."
        # Dialogue remains in the screenplay block; image prompts describe the visible moment,
        # never truncate spoken lines or ask an image model to render dialogue text.
        shot_notes = "; ".join(_clean_text(item.get("purpose") or item.get("shot"), 220) for item in scene.get("shot_list", []) if isinstance(item, dict))[:700]
        loc = scene.get("location_continuity") if isinstance(scene.get("location_continuity"), dict) else {}
        loc_text = _clean_text(loc.get("name") or scene.get("visual_direction"), 400)
        actions = _readable_scene_actions(scene.get("character_actions"))
        profiles = scene.get("character_profiles", [])
        shot_focus = scene.get("asset_shot") if isinstance(scene.get("asset_shot"), dict) else {}
        focus_subject = _clean_text(shot_focus.get("subject"), 160)
        # A single-character shot must not carry every scene character into its image prompt.
        # Keep all profiles for master/two-shots or when the authored subject cannot be matched.
        def matches_focus(name: Any) -> bool:
            normalized_name = _clean_text(name, 100).casefold()
            normalized_subject = focus_subject.casefold()
            return not normalized_subject or bool(normalized_name and normalized_name in normalized_subject)
        focused_profiles = [item for item in profiles if isinstance(item, dict) and (matches_focus(item.get("name")) if focus_subject else True)]
        cast_text = "; ".join(_clean_text(item.get("name"), 80) + ": " + _clean_text(item.get("appearance"), 180) for item in focused_profiles)[:700]
        costume_items = [item for item in scene.get("costume_props", []) if isinstance(item, dict)]
        focused_costumes = [item for item in costume_items if (matches_focus(item.get("character") or item.get("character_name")) if focus_subject else True)]
        costume_text = "; ".join(_clean_text(item.get("character") or item.get("character_name"), 80) + " memakai " + _clean_text(item.get("costume"), 180) for item in focused_costumes)[:500]
        prop_sources = [item for item in scene.get("costume_props", []) if isinstance(item, dict)]
        focus_matches_character = any(
            matches_focus(item.get("character") or item.get("character_name")) for item in prop_sources
        ) if focus_subject else False
        def matches_focus_prop(value: Any) -> bool:
            candidate = _clean_text(value, 300).casefold()
            target = focus_subject.casefold()
            if not target or not candidate:
                return False
            if target in candidate or candidate in target:
                return True
            target_terms = set(re.findall(r"[a-z0-9-]+", target))
            candidate_terms = set(re.findall(r"[a-z0-9-]+", candidate))
            return len(target_terms & candidate_terms) >= 2
        if not focus_subject:
            focused_prop_sources = prop_sources
        elif focus_matches_character:
            focused_prop_sources = [item for item in prop_sources if matches_focus(item.get("character") or item.get("character_name"))]
        else:
            # Object/detail shots carry only prop notes that identify the pictured object.
            focused_prop_sources = [item for item in prop_sources if matches_focus_prop(item.get("props"))]
        legacy_prop_text = "; ".join(
            _clean_text(item.get("character") or item.get("character_name"), 80) + ": " + _clean_text(item.get("props"), 180)
            for item in focused_prop_sources if item.get("props")
        )
        structured_prop_entries = []
        for item in prop_sources:
            character_name = item.get("character") or item.get("character_name")
            for prop in item.get("prop_items", []) if isinstance(item.get("prop_items"), list) else []:
                if not isinstance(prop, dict):
                    continue
                owner = _clean_text(prop.get("owner") or prop.get("original_owner"), 80)
                is_shared = owner.casefold() in {"shared", "bersama", "set", "properti set"}
                prop_name = prop.get("name") or prop.get("prop_name")
                if (not focus_subject or matches_focus(character_name) or is_shared
                        or (not focus_matches_character and matches_focus_prop(prop_name))):
                    structured_prop_entries.append(prop)
        structured_prop_text = "; ".join(
            _clean_text(prop.get("name") or prop.get("prop_name"), 120)
            + " [pemilik: " + (_clean_text(prop.get("owner") or prop.get("original_owner"), 80) or "belum ditetapkan")
            + "; penguasaan: " + (_clean_text(prop.get("custody") or prop.get("held_by"), 80) or "belum ditetapkan")
            + "; penempatan: " + (_clean_text(prop.get("placement") or prop.get("location"), 120) or "belum ditetapkan")
            + "; kondisi: " + (_clean_text(prop.get("state") or prop.get("condition"), 120) or "belum ditetapkan")
            + "; aksi: " + (_clean_text(prop.get("action"), 160) or "tidak disebutkan") + "]"
            for prop in structured_prop_entries
        )
        prop_text = "; ".join(part for part in (legacy_prop_text, structured_prop_text) if part)[:900]
        cast_count = len({ _clean_text(item.get("name"), 80).casefold() for item in profiles if isinstance(item, dict) and _clean_text(item.get("name"), 80) })
        speaker_count = len({ _clean_text(turn.get("speaker"), 80).casefold() for turn in scene.get("dialogue_turns", []) if isinstance(turn, dict) and _clean_text(turn.get("speaker"), 80) })
        has_multiple_characters = speaker_count > 1 if scene.get("dialogue_turns") else cast_count > 1
        if shot_focus:
            focus_subject = _clean_text(shot_focus.get("subject"), 100) or "subjek yang ditentukan"
            focus_framing = _clean_text(shot_focus.get("framing"), 160) or "framing sesuai kebutuhan shot"
            focus_purpose = _clean_text(shot_focus.get("purpose"), 300) or "momen visual sesuai screenplay"
            focus_blocking = _clean_text(shot_focus.get("blocking") or shot_focus.get("action"), 300)
            if focus_blocking:
                actions = focus_blocking
            coverage = (f"Ini satu aset untuk satu shot saja: {focus_framing}, subjek {focus_subject}, tujuan {focus_purpose}. "
                        "Blocking adegan lengkap hanya konteks kontinuitas; tampilkan hanya subjek yang disebut untuk shot ini. "
                        "Jangan tampilkan karakter lain kecuali framing atau blocking shot ini secara eksplisit menyebut mereka terlihat. "
                        "Jangan membuat montage, split-screen, kolase, atau beberapa sudut kamera dalam satu gambar.")
        else:
            coverage = ("Gunakan master two-shot, over-the-shoulder, shot-reverse-shot, serta reaction close-up untuk karakter yang hadir."
                        if has_multiple_characters else
                        "Gunakan single-character framing, close-up ekspresi, detail insert, dan perubahan blocking; jangan menambahkan lawan bicara atau reaction shot karakter yang tidak hadir.")
        prompt = ("Buat satu still film fiksi orisinal dengan rasio kanvas proyek untuk SCENE " + str(scene.get("scene_number")) + ". Pilih satu momen representatif dari adegan; still ini bukan pengganti rangkaian shot atau shot-reverse-shot. Adegan spesifik: " + _clean_text(scene.get("visual_direction"), 700) + ". Aksi/blocking: " + actions + ". Lokasi: " + loc_text + ". Pemeran/penampilan: " + (cast_text or "gunakan pemeran rekaan konsisten yang sudah ditetapkan pada continuity bible") + ". Kostum: " + (costume_text or "jangan mengubah kostum yang telah terlihat pada scene sebelumnya") + ". Properti: " + (prop_text or "pertahankan properti yang sudah ditetapkan; jangan menambah objek penting tanpa dasar screenplay") + ". Panduan cakupan dialog untuk produksi video: " + (shot_notes or coverage) + ". " + coverage + " Jangan membuat poster. Tanpa teks, logo, watermark, UI, infografik, aktor nyata, atau karakter/IP yang sudah ada.")
        verification = "Pastikan visual menunjukkan adegan yang dimainkan dan mendukung dialog; cek konsistensi pemeran dan jangan meniru aktor atau adegan berhak cipta."
        priority = "high"
    elif film_topic or _has_any_term(source, ("drakor", "drama korea", "k-drama", "serial korea", "the glory", "film drama")):
        asset_type = "licensed_footage_or_labeled_reenactment"
        reason = "Analisis film/drama membutuhkan cuplikan berlisensi atau B-roll sinematik; jangan salah memilih rekaman layar."
        brief = "Pilih cuplikan/still resmi yang hak penggunaannya tersedia, atau buat rekonstruksi sinematik orisinal yang diberi label ilustrasi."
        prompt = "Susun visual sinematik untuk analisis drama Korea: lokasi, atmosfer, detail properti, ekspresi karakter, dan momen yang relevan dengan narasi. Gunakan cuplikan resmi hanya jika hak penggunaan tersedia; alternatifnya gunakan karakter rekaan dan rekonstruksi yang jelas bukan cuplikan serial asli. Jangan buat UI, screen recording, atau arsip palsu."
        verification = "Periksa sumber, lisensi, konteks adegan, dan label rekonstruksi. Jangan meniru wajah aktor atau mengklaim ilustrasi sebagai footage serial asli."
        priority = "high"
    elif risk:
        asset_type = "existing_asset"
        reason = "Topik memuat risiko atau klaim yang perlu bukti terverifikasi; gunakan sumber primer atau rekaman nyata, bukan ilustrasi yang seolah-olah bukti."
        brief = "Pilih dokumen, tangkapan layar, pernyataan resmi, atau rekaman konteks yang benar-benar mendukung klaim narasi."
        prompt = "Susun visual bukti yang autentik dan relevan. Tampilkan sumber/tanggal bila tersedia; samarkan data pribadi; jangan membuat bukti, logo, notifikasi, atau kejadian palsu."
        verification = "Wajib cocokkan setiap visual dengan sumber yang dapat diperiksa. Jika bukti tidak tersedia, tampilkan konteks netral dan nyatakan keterbatasannya."
        priority = "high"
    elif software:
        asset_type = "screen_recording"
        reason = "Adegan menjelaskan software atau tindakan pada layar; rekaman layar produk nyata lebih akurat daripada UI buatan AI."
        brief = "Rekam aplikasi/perangkat yang benar-benar digunakan, mulai dari kondisi awal hingga tindakan yang dijelaskan selesai."
        prompt = "Buat shot list rekaman layar dari aplikasi nyata: tampilkan hanya langkah yang disebut narasi, gerakkan kursor/tap secara jelas, gunakan versi UI aktual, dan sembunyikan akun, pesan, serta data pribadi. Jangan menggambar UI palsu."
        verification = "Periksa nama menu, versi aplikasi, alur tombol, dan hasil tindakan pada perangkat nyata sebelum merekam."
        priority = "high"
    elif data:
        asset_type = "chart"
        reason = "Adegan membahas angka, statistik, atau perbandingan sehingga visual data lebih mudah dibaca."
        brief = "Buat grafik sederhana hanya dari angka dan periode yang sudah disediakan atau diverifikasi."
        prompt = "Rancang satu grafik editorial yang bersih dengan judul, unit, periode, label terbaca, dan catatan sumber. Gunakan hanya nilai yang diberikan dalam naskah/sumber terverifikasi; jika nilai belum tersedia, sisakan placeholder bertanda DATA DIPERLUKAN dan jangan mengarang angka."
        verification = "Semua nilai, unit, periode, dan sumber wajib diverifikasi. Jangan menyimpulkan tren dari data yang tidak tersedia."
        priority = "high"
    elif history:
        asset_type = "b_roll"
        reason = "Adegan historis membutuhkan konteks visual periode/tempat dan pemisahan jelas antara arsip asli dengan rekonstruksi."
        brief = "Cari footage dokumenter atau foto arsip berlisensi yang sesuai periode; bila tidak ada, gunakan rekonstruksi ilustratif yang diberi label."
        prompt = "Cari atau susun B-roll dokumenter dengan detail periode, lokasi, benda, dan suasana yang relevan. Jangan mengklaim visual generatif sebagai arsip asli; tandai rekonstruksi secara eksplisit."
        verification = "Verifikasi tanggal, lokasi, identitas objek, lisensi, dan status arsip atau rekonstruksi."
        priority = "high"
    elif _has_any_term(source, ("drakor", "drama korea", "film", "adegan", "tokoh", "karakter", "dialog", "romantis", "romansa", "perpisahan", "keluarga", "cinta")):
        asset_type = "ai_image"
        reason = "Adegan film/drama fiksi membutuhkan visual sinematik dengan karakter dan lokasi yang konsisten, bukan infografik atau UI teknologi."
        brief = "Buat still sinematik dari adegan fiksi orisinal. Pertahankan identitas karakter, kostum, properti, lokasi, dan suasana antaradegan."
        prompt = "Buat still film sinematik widescreen 16:9 untuk adegan fiksi orisinal sesuai narasi. Gunakan karakter rekaan, bukan aktor nyata atau karakter/IP dari drama yang sudah ada; tampilkan ekspresi dan blocking yang sesuai emosi, detail produksi natural, pencahayaan filmik, tanpa teks, logo, watermark, UI, atau elemen infografik. Jaga kontinuitas wajah, rambut, kostum, properti, dan lokasi pada semua adegan."
        verification = "Pastikan visual menggambarkan adegan fiksi orisinal, bukan foto aktor atau materi berhak cipta yang disamarkan; cek konsistensi karakter dan kesesuaian dengan narasi."
        priority = "high"
    elif explicit_visual:
        asset_type = "diagram"
        reason = "Narasi menjelaskan hubungan atau mekanisme yang lebih jelas jika divisualisasikan sebagai diagram."
        brief = "Buat diagram alur/arsitektur dengan node dan hubungan yang persis sesuai penjelasan."
        prompt = "Rancang diagram minimal dengan hierarki jelas, label singkat berbahasa Indonesia, arah panah konsisten, dan hanya komponen yang disebut atau diverifikasi. Jangan menambah komponen teknis yang tidak didukung."
        verification = "Tinjau urutan, nama komponen, arah hubungan, dan kelengkapan diagram terhadap sumber atau narasi."
        priority = "medium"
    else:
        asset_type = "ai_image"
        reason = "Adegan bersifat konseptual dan tidak memerlukan bukti UI, data, atau arsip autentik."
        brief = "Gunakan satu ilustrasi konseptual yang mendukung gagasan utama tanpa menyamar sebagai foto kejadian nyata."
        prompt = "Buat ilustrasi editorial realistis-konseptual tentang gagasan utama adegan; satu subjek fokus, komposisi sederhana, ruang aman untuk subtitle, palet kanal konsisten, tanpa teks, logo, antarmuka, angka, atau klaim faktual yang dibuat-buat."
        verification = "Pastikan ilustrasi tidak disalahartikan sebagai dokumentasi kejadian nyata dan tidak memuat teks/identitas palsu."
        priority = "medium"

    group = "continuity:fictional_cast_and_world" if content_mode == "fictional_screenplay" else f"continuity:{asset_type}"
    continuity = (
        "Pertahankan desain subjek, warna, properti, skala, arah cahaya, dan sudut pandang pada aset lain dalam kelompok ini."
        if asset_type in {"ai_image", "b_roll", "diagram", "motion_graphic"}
        else "Pertahankan versi aplikasi, perangkat, sumber, konteks, dan penyamaran data pribadi secara konsisten."
    )
    return {
        "asset_id": f"scene-{scene['scene_number']}-asset-1",
        "scene_number": scene["scene_number"],
        "asset_type": asset_type,
        "priority": priority,
        "reason": reason,
        "subject_brief": brief,
        "generation_or_capture_prompt": prompt,
        "continuity_group": group,
        "continuity_requirements": continuity,
        "verification_requirements": verification,
        "asset_status": "needs_creation_or_sourcing",
        "index": index,
    }


def _direct_scene_asset_briefs(scene: dict[str, Any], index: int, content_mode: str, topic: str = '') -> list[dict[str, Any]]:
    """Create a distinct still brief for every authored/generated screenplay shot."""
    if content_mode != "fictional_screenplay":
        return [_direct_asset_brief(scene, index, content_mode, topic)]
    shots = [item for item in scene.get("shot_list", []) if isinstance(item, dict)]
    if not shots:
        return [_direct_asset_brief(scene, index, content_mode, topic)]
    assets: list[dict[str, Any]] = []
    for shot_index, shot in enumerate(shots, 1):
        shot_scene = {**scene, "shot_list": [shot], "asset_shot": shot}
        asset = _direct_asset_brief(shot_scene, index, content_mode, topic)
        asset["asset_id"] = f"scene-{scene['scene_number']}-shot-{shot_index:02d}"
        asset["shot_index"] = shot_index
        asset["shot_type"] = _clean_text(shot.get("shot"), 100) or "shot"
        asset["subject_brief"] = (
            f"{_clean_text(shot.get('framing'), 160) or 'Framing sesuai shot'} — "
            f"{_clean_text(shot.get('subject'), 100) or 'subjek sesuai screenplay'}. "
            f"{_clean_text(shot.get('purpose'), 350) or 'Momen visual sesuai screenplay.'}"
        )
        assets.append(asset)
    return assets


def _asset_prompt_block(asset: dict[str, Any]) -> str:
    return (
        f"ASSET {asset['asset_id']} | {asset['asset_type']} | prioritas {asset['priority']}\n"
        f"ALASAN: {asset['reason']}\n"
        f"BRIEF: {asset['subject_brief']}\n"
        f"PROMPT / SHOT LIST: {asset['generation_or_capture_prompt']}\n"
        f"KELOMPOK KONTINUITAS: {asset['continuity_group']} — {asset['continuity_requirements']}\n"
        f"VERIFIKASI: {asset['verification_requirements']}\n"
        "STATUS: aset belum dibuat atau diambil; perlu sourcing/capture dan review manual."
    )


def _scene_prompt_block(scene: dict[str, Any]) -> str:
    parts = [
        f"SCENE {scene['scene_number']} ({scene['duration_seconds']}s)",
        f"NARASI / VOICE-OVER: {scene.get('narration', '') or 'Tidak ada voice-over.'}",
        "DIALOG ANTARKARAKTER: " + ("\n".join(
            f"{turn.get('speaker', 'TOKOH')}: {turn.get('line', '')} ({turn.get('delivery', '')})"
            for turn in scene.get("dialogue_turns", [])
        ) or "Tidak ada dialog."),
        f"AKSI & BLOCKING: {scene.get('character_actions', '') or 'Sesuai arahan visual.'}",
    ]
    if scene.get("content_mode") == "fictional_screenplay":
        speakers = list(dict.fromkeys(
            _clean_text(turn.get("speaker"), 100)
            for turn in scene.get("dialogue_turns", [])
            if isinstance(turn, dict) and _clean_text(turn.get("speaker"), 100)
        ))
        performance = (
            "Semua dialog diucapkan langsung oleh karakter yang terlihat; tidak ada monolog batin, voice-over, atau narator. "
            "Gunakan shot-reverse-shot dan reaksi pendengar setelah giliran dialog."
            if len(speakers) > 1 else
            "Dialog diucapkan langsung oleh karakter tunggal yang terlihat; tidak ada monolog batin, voice-over, atau narator. "
            "Pertahankan cakupan solo; jangan memotong ke pendengar, menciptakan lawan bicara, atau menampilkan reaksi karakter yang tidak hadir."
        )
        parts.append("PERFORMA DIALOG: " + performance)
    if scene.get("shot_list"):
        parts.append("SHOT LIST:\n" + "\n".join(
            f"- {item.get('shot', 'shot')} | {item.get('framing', '')} | {item.get('subject', '')} | {item.get('purpose', '')}"
            for item in scene.get("shot_list", []) if isinstance(item, dict)
        ))
    parts.extend([
        f"VISUAL AWAL: {scene['visual_direction']}",
        f"JENIS VISUAL: {scene['visual_kind']}",
        f"SHOT: {scene['shot_type']}",
        f"KOMPOSISI: {scene['composition']}",
        f"KAMERA: {scene['camera_direction']} | profil: {scene['camera_profile']}",
        f"LINGKUNGAN: {scene['environment']} | cahaya: {scene['lighting']} | kepadatan: {scene['visual_density']}",
        f"TEKS LAYAR: {scene['on_screen_text'] or 'Tidak perlu teks tambahan'}",
        f"AREA SUBTITLE: {scene['subtitle_safe_area']}",
        f"KESINAMBUNGAN: {scene['continuity']}",
        f"TRANSISI KELUAR: {scene['transition_out']}",
        f"AUDIO: {scene['audio_notes']}",
        f"CATATAN: {scene['generation_note']}",
        "ARAHAN ASET PER SHOT:\n" + "\n\n".join(_asset_prompt_block(asset) for asset in scene.get("asset_briefs", [])),
    ])
    if scene.get("production_warnings"):
        parts.append("PERINGATAN PRODUKSI: " + " ".join(scene["production_warnings"]))
    return "\n".join(parts)


@router.post("/api/production/muse-pack")
def create_muse_pack(payload: MusePackRequest):
    narratives = _load_catalog("narrative_styles.id.json")["styles"]
    visuals = _load_catalog("visual_profiles.id.json")["profiles"]
    narrative = _by_id(narratives, payload.narrative_style_id, "Gaya narasi")
    visual = _by_id(visuals, payload.visual_profile_id, "Profil visual")

    content_mode = detect_content_mode(payload.topic, payload.narration_only) if payload.content_mode == "auto" else payload.content_mode
    if not payload.narration_only.strip() and not any(scene.dialogue_turns for scene in payload.scenes):
        raise HTTPException(status_code=422, detail="Production Pack memerlukan narasi atau dialog.")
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
    if "canvas" in locked_fields and identity.get("default_canvas_ratio"):
        effective_visual["canvas"]["aspect_ratio"] = identity["default_canvas_ratio"]
    # An explicitly selected cinematic-film profile is a project-level format choice.
    if content_mode == "fictional_screenplay" and visual.get("canvas", {}).get("aspect_ratio"):
        effective_visual["canvas"]["aspect_ratio"] = visual["canvas"]["aspect_ratio"]
    if "branding" in locked_fields:
        effective_visual.setdefault("branding", {})
        effective_visual["branding"].update({
            "channel_name": identity.get("channel_name", ""),
            "logo_instruction": identity.get("logo_instruction", ""),
            "watermark_text": identity.get("watermark_text", ""),
        })
    if "typography" in locked_fields and identity.get("typography"):
        effective_visual["subtitle"]["font"] = identity["typography"]
    if "brand_voice" in locked_fields and identity.get("brand_voice"):
        effective_visual["brand_voice"] = identity["brand_voice"]

    canvas = effective_visual["canvas"]
    subtitle = effective_visual["subtitle"]
    mode_label = {"fictional_screenplay": "FILM DRAMA FIKSI / SCREENPLAY", "documentary_analysis": "DOKUMENTER / ANALISIS", "faceless_narrative": "FACELESS NARATIF"}[content_mode]
    global_instructions = (
        f"MODE KONTEN: {mode_label}. Topik: {payload.topic}. Format: {payload.content_format}. "
        f"Gaya narasi: {narrative['name']}. {narrative['description']} "
        f"Aturan pembuka: {narrative['writing_rules']['opening']} "
        f"Struktur: {narrative['writing_rules']['story_structure']}. "
        f"Ritme: {narrative['writing_rules']['sentence_rhythm']}. "
        f"Profil visual: {visual['name']}. Lingkungan: {effective_visual['background']['environment']}. "
        f"Identitas kanal: {identity.get('channel_name', 'tanpa nama kanal')}; gaya merek: {identity.get('brand_voice', 'ikuti gaya narasi terpilih')}. "
        f"Color grading: {effective_visual['color']['grading']}; palet: {effective_visual['color'].get('palette', 'default')}. "
        f"Gerak kamera: {', '.join(effective_visual['motion']['camera'])}. "
        "Jaga konsistensi objek, lokasi, pencahayaan, dan palet antarscene."
    )
    directed_scenes = [
        _direct_scene(scene.model_dump(), effective_visual, index, len(ordered_scenes), content_mode, payload.topic)
        for index, scene in enumerate(ordered_scenes)
    ]
    continuity_bibles = _screenplay_bibles(directed_scenes) if content_mode == "fictional_screenplay" else {"character_bible": [], "location_bible": [], "costume_prop_bible": [], "continuity_warnings": []}
    if content_mode == "fictional_screenplay":
        for scene in directed_scenes:
            scene["content_mode"] = content_mode
            for turn in scene.get("dialogue_turns", []):
                delivery = _clean_text(turn.get("delivery"), 300)
                if re.search(r"dalam hati|suara batin|monolog batin|voice[- ]?over", delivery, re.IGNORECASE):
                    turn["delivery"] = "berbisik pelan dan terdengar langsung oleh lawan bicara"
                    scene.setdefault("production_warnings", []).append("Delivery dialog yang semula ditandai sebagai suara batin dinormalisasi menjadi dialog terucap; periksa maksud adegan.")
    for index, scene in enumerate(directed_scenes):
        scene["asset_briefs"] = _direct_scene_asset_briefs(scene, index, content_mode, payload.topic)
    visual_asset_plan = [asset for scene in directed_scenes for asset in scene["asset_briefs"]]
    scene_blocks = [_scene_prompt_block(scene) for scene in directed_scenes]
    bible_block = ""
    if content_mode == "fictional_screenplay":
        bible_block = (
            "\n\nCHARACTER BIBLE\n" + "\n".join(
                f"- {item['name']} | peran: {item['role'] or 'belum ditetapkan'} | penampilan: {item['appearance'] or 'belum ditetapkan'} | performa suara: {item['voice_and_performance'] or 'belum ditetapkan'} | ciri: {item['distinctive_details'] or 'belum ditetapkan'}"
                for item in continuity_bibles["character_bible"]
            ) + "\n\nLOCATION BIBLE\n" + "\n".join(
                f"- {item['name']} | interior/eksterior: {item['interior_exterior']} | waktu/cuaca: {item['time_and_weather']} | set: {item['set_details']} | cahaya: {item['lighting']} | scene: {item['source_scenes']}"
                for item in continuity_bibles["location_bible"]
            ) + "\n\nCOSTUME & PROP BIBLE\n" + "\n".join(
                f"- {item['character']} | kostum: {item['costume']} | properti: {item['props']} | kontinuitas: {item['continuity_notes']} | rincian scene: {item.get('scene_details', [])}"
                for item in continuity_bibles["costume_prop_bible"]
            ) + "\n\nPROP CONTINUITY LEDGER\n" + ("\n".join(
                f"- {item['name']} | pemilik awal: {item['owner'] or 'belum ditetapkan'} | riwayat: " + "; ".join(
                    f"Scene {detail['scene_number']}: karakter={detail['character'] or 'tidak disebutkan'}, penguasaan={detail['custody'] or 'tidak disebutkan'}, penempatan={detail['placement'] or 'tidak disebutkan'}, kondisi={detail['state'] or 'tidak disebutkan'}, aksi={detail['action'] or 'tidak disebutkan'}"
                    for detail in item['scene_details']
                ) for item in continuity_bibles["prop_continuity_ledger"]
            ) or "Belum ada properti terstruktur; jangan mengarang kepemilikan atau perpindahan properti.") + "\n\nCONTINUITY WARNINGS\n" + ("\n".join("- " + warning for warning in continuity_bibles["continuity_warnings"]) or "Tidak ada konflik terdeteksi dari data yang diberikan.") + "\nAturan: kostum hanya berubah jika screenplay menyatakan perubahan. Properti harus mempertahankan identitas, pemilik, penguasaan, penempatan, dan kondisi; perpindahan tangan atau perubahan kondisi harus mengikuti aksi/serah-terima yang tertulis. Properti set bersama tidak otomatis menjadi milik karakter. Field yang tidak disebutkan berarti tidak diketahui, bukan berarti benda hilang. Jangan mengarang perubahan wajah, pakaian, properti, lokasi, waktu, atau cahaya. Selesaikan setiap warning sebelum produksi.\n"
            
        )
    muse_prompt = (
        ("Produksi film drama fiksi berdasarkan screenplay dan dialog. Perankan karakter; jangan mengubah dialog atau menambahkan narator yang menceritakan ulang. Terapkan shot-reverse-shot hanya ketika dua karakter atau lebih hadir; adegan satu karakter memakai single coverage dan detail ekspresi. "
         if content_mode == "fictional_screenplay" else
         "Buat video faceless dokumenter/naratif berdasarkan narasi dan arahan adegan. Jangan mengubah narasi atau menambah fakta. ")
        + "Ikuti urutan adegan dan pertahankan kesinambungan visual.\n\n"
        f"ARAHAN GLOBAL\n{global_instructions}\n\n"
        + bible_block
        + f"KANVAS: rasio {canvas['aspect_ratio']}; komposisi {canvas['composition']}; safe zone {canvas['safe_zone']}.\n"
        + f"SUBTITLE: mode {subtitle['mode']}; font {subtitle['font']}; warna {subtitle['color']}; "
        + f"highlight {subtitle['highlight']}; posisi {subtitle['position']}; maksimal {subtitle['max_lines']} baris.\n"
        + f"SCENE-BY-SCENE\n\n" + "\n\n".join(scene_blocks)
    )
    return {
        "schema_version": 2,
        "content_mode": content_mode,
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
        "scene_directions": directed_scenes,
        "visual_asset_plan": visual_asset_plan,
        **continuity_bibles,
        "muse_prompt": muse_prompt,
        "limitations": [
            "Muse dipakai secara manual; endpoint ini hanya menyiapkan production pack, bukan mengirim job ke Muse.",
            "Periksa apakah Muse benar-benar menerapkan rasio kanvas, font, subtitle, transisi, watermark, dan audio yang diminta.",
            "Periksa sinkronisasi narasi, ejaan subtitle, kesinambungan visual, serta hak penggunaan aset sebelum ekspor.",
            "Gaya dan struktur meningkatkan konsistensi editorial, bukan menjamin konten viral.",
            "Visual Asset Director hanya membuat brief dan prompt aset; tidak mengunduh, menghasilkan, atau melisensikan aset secara otomatis.",
            "Rekaman layar hanya untuk tutorial software; grafik wajib memakai data terverifikasi; arsip dan rekonstruksi harus dibedakan.",
            "Untuk screenplay, periksa dialog antarkarakter, reaksi pendengar, blocking, kontinuitas pemeran, dan durasi dialog; jangan menggantinya dengan voice-over dokumenter."
        ],
    }


# CP-18 persistence: one channel identity per local studio and reusable user presets.
IDENTITY_DEFAULTS: dict[str, Any] = {
    "channel_name": "UCENG TECH",
    "brand_voice": "informatif, santai, jelas, dan tidak berlebihan",
    "target_audience": "penonton Indonesia",
    "topic_categories": [],
    "default_canvas_ratio": "9:16",
    "default_narrative_style_id": "narrative.classic_documentary",
    "default_visual_profile_id": "visual.minimalist",
    "subtitle_rule": "Subtitle ringkas, kontras tinggi, maksimal dua baris.",
    "palette": {"primary": "#0B1220", "secondary": "#15243A", "accent": "#00D9FF", "text": "#F4F7FB"},
    "typography": "Sans-serif modern, tebal untuk kata kunci, mudah dibaca di layar ponsel.",
    "logo_instruction": "Gunakan logo kanal hanya pada posisi aman dan konsisten.",
    "watermark_text": "UCENG TECH",
    "locked_fields": ["palette", "subtitle_rule", "branding"],
}


class ChannelIdentityRequest(BaseModel):
    channel_name: str = Field(default="UCENG TECH", min_length=2, max_length=80)
    brand_voice: str = Field(default=IDENTITY_DEFAULTS["brand_voice"], min_length=3, max_length=300)
    target_audience: str = Field(default=IDENTITY_DEFAULTS["target_audience"], min_length=3, max_length=200)
    topic_categories: list[str] = Field(default_factory=lambda: list(IDENTITY_DEFAULTS["topic_categories"]), max_length=20)
    default_canvas_ratio: Literal["9:16", "4:5", "1:1", "16:9", "4:3"] = "9:16"
    default_narrative_style_id: str = "narrative.classic_documentary"
    default_visual_profile_id: str = "visual.minimalist"
    subtitle_rule: str = Field(default=IDENTITY_DEFAULTS["subtitle_rule"], max_length=500)
    palette: dict[str, str] = Field(default_factory=lambda: dict(IDENTITY_DEFAULTS["palette"]))
    typography: str = Field(default=IDENTITY_DEFAULTS["typography"], max_length=500)
    logo_instruction: str = Field(default=IDENTITY_DEFAULTS["logo_instruction"], max_length=500)
    watermark_text: str = Field(default="UCENG TECH", max_length=80)
    locked_fields: list[Literal["palette", "subtitle_rule", "canvas", "branding", "typography", "brand_voice"]] = Field(default_factory=lambda: list(IDENTITY_DEFAULTS["locked_fields"]))


class CustomPresetRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)
    narrative_style_id: str
    visual_profile_id: str
    overrides: dict[str, Any] = Field(default_factory=dict)


def _validate_style_pair(narrative_id: str, visual_id: str) -> None:
    narratives = _load_catalog("narrative_styles.id.json")["styles"]
    visuals = _load_catalog("visual_profiles.id.json")["profiles"]
    _by_id(narratives, narrative_id, "Gaya narasi")
    _by_id(visuals, visual_id, "Profil visual")


@router.get("/api/channel-identity")
def get_channel_identity():
    with database_connection() as conn:
        row = conn.execute("SELECT identity_json, updated_at FROM channel_identity WHERE id = 1").fetchone()
        if row is None:
            identity = dict(IDENTITY_DEFAULTS)
            conn.execute(
                "INSERT INTO channel_identity (id, identity_json) VALUES (1, ?)",
                (json.dumps(identity, ensure_ascii=False),),
            )
            return {"identity": identity, "updated_at": None}
    return {"identity": json.loads(row["identity_json"]), "updated_at": row["updated_at"]}


@router.put("/api/channel-identity")
def save_channel_identity(payload: ChannelIdentityRequest):
    _validate_style_pair(payload.default_narrative_style_id, payload.default_visual_profile_id)
    identity = payload.model_dump()
    identity["topic_categories"] = [item.strip() for item in identity["topic_categories"] if item.strip()]
    if len(identity["palette"]) > 12 or any(len(k) > 32 or len(v) > 32 for k, v in identity["palette"].items()):
        raise HTTPException(status_code=422, detail="Format palet warna tidak valid.")
    with database_connection() as conn:
        conn.execute(
            """INSERT INTO channel_identity (id, identity_json, updated_at) VALUES (1, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(id) DO UPDATE SET identity_json = excluded.identity_json, updated_at = CURRENT_TIMESTAMP""",
            (json.dumps(identity, ensure_ascii=False),),
        )
        row = conn.execute("SELECT updated_at FROM channel_identity WHERE id = 1").fetchone()
    return {"identity": identity, "updated_at": row["updated_at"]}


@router.get("/api/styles/custom-presets")
def list_custom_presets():
    with database_connection() as conn:
        rows = conn.execute("SELECT * FROM custom_style_presets ORDER BY updated_at DESC, id DESC").fetchall()
    return {"items": [{**dict(row), "overrides": json.loads(row["overrides_json"])} for row in rows]}


@router.post("/api/styles/custom-presets", status_code=201)
def create_custom_preset(payload: CustomPresetRequest):
    _validate_style_pair(payload.narrative_style_id, payload.visual_profile_id)
    with database_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO custom_style_presets
            (name, description, narrative_style_id, visual_profile_id, overrides_json)
            VALUES (?, ?, ?, ?, ?)""",
            (payload.name.strip(), payload.description.strip(), payload.narrative_style_id,
             payload.visual_profile_id, json.dumps(payload.overrides, ensure_ascii=False)),
        )
        row = conn.execute("SELECT * FROM custom_style_presets WHERE id = ?", (cursor.lastrowid,)).fetchone()
    result = dict(row)
    result["overrides"] = json.loads(result.pop("overrides_json"))
    return result


@router.put("/api/styles/custom-presets/{preset_id}")
def update_custom_preset(preset_id: int, payload: CustomPresetRequest):
    _validate_style_pair(payload.narrative_style_id, payload.visual_profile_id)
    with database_connection() as conn:
        cursor = conn.execute(
            """UPDATE custom_style_presets SET name = ?, description = ?, narrative_style_id = ?,
            visual_profile_id = ?, overrides_json = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?""",
            (payload.name.strip(), payload.description.strip(), payload.narrative_style_id,
             payload.visual_profile_id, json.dumps(payload.overrides, ensure_ascii=False), preset_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Preset kustom tidak ditemukan.")
        row = conn.execute("SELECT * FROM custom_style_presets WHERE id = ?", (preset_id,)).fetchone()
    result = dict(row)
    result["overrides"] = json.loads(result.pop("overrides_json"))
    return result


@router.delete("/api/styles/custom-presets/{preset_id}", status_code=204)
def delete_custom_preset(preset_id: int):
    with database_connection() as conn:
        cursor = conn.execute("DELETE FROM custom_style_presets WHERE id = ?", (preset_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Preset kustom tidak ditemukan.")
    return None
