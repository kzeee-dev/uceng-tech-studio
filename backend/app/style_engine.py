"""Context-aware content style catalog and manual Muse production-pack export."""
from __future__ import annotations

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

def _has_any_term(source: str, terms: tuple[str, ...]) -> bool:
    """Match whole words/phrases so e.g. 'menunjukkan' does not match 'menu'."""
    return any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", source, flags=re.IGNORECASE) for term in terms)



def _direct_scene(scene: dict[str, Any], profile: dict[str, Any], index: int, total: int, content_mode: str = 'faceless_narrative', topic: str = '') -> dict[str, Any]:
    source = f"{scene.get('narration', '')} {scene.get('visual_direction', '')} {scene.get('character_actions', '')}".lower()
    film_topic = _has_any_term((topic or '').lower(), ('drakor', 'drama korea', 'k-drama', 'the glory', 'film drama', 'serial korea'))
    if content_mode == 'fictional_screenplay':
        visual_kind = 'original_cinematic_fictional_scene'
        shot = 'cinematic_master_shot_and_dialogue_coverage'
        composition = 'Karakter saling berinteraksi; gunakan two-shot, over-shoulder, shot-reverse-shot, ekspresi pendengar, dan ruang subtitle. Bukan UI atau infografik.'
        movement = 'motivated cinematic dolly; cut to listening character on responses'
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
    return {
        **scene,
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
        prompt = "Buat still film fiksi orisinal 16:9. Tampilkan karakter rekaan yang sedang berinteraksi dalam two-shot, over-shoulder atau shot-reverse-shot; jangan hanya menggambarkan orang sendirian atau poster. Jaga wajah, rambut, kostum, lokasi, waktu, properti, dan cahaya konsisten. Tanpa teks, logo, watermark, UI, infografik, aktor nyata, atau karakter/IP yang sudah ada."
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

    group = f"continuity:{asset_type}"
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
    return (
        f"SCENE {scene['scene_number']} ({scene['duration_seconds']}s)\n"
        f"NARASI / VOICE-OVER: {scene.get('narration', '') or 'Tidak ada voice-over.'}\n"
        f"DIALOG ANTARKARAKTER: " + ("\n".join(f"{turn.get('speaker', 'TOKOH')}: {turn.get('line', '')} ({turn.get('delivery', '')})" for turn in scene.get('dialogue_turns', [])) or "Tidak ada dialog.") + "\n"
        f"AKSI & BLOCKING: {scene.get('character_actions', '') or 'Sesuai arahan visual.'}\n"
        f"VISUAL AWAL: {scene['visual_direction']}\n"
        f"JENIS VISUAL: {scene['visual_kind']}\n"
        f"SHOT: {scene['shot_type']}\n"
        f"KOMPOSISI: {scene['composition']}\n"
        f"KAMERA: {scene['camera_direction']} | profil: {scene['camera_profile']}\n"
        f"LINGKUNGAN: {scene['environment']} | cahaya: {scene['lighting']} | kepadatan: {scene['visual_density']}\n"
        f"TEKS LAYAR: {scene['on_screen_text'] or 'Tidak perlu teks tambahan'}\n"
        f"AREA SUBTITLE: {scene['subtitle_safe_area']}\n"
        f"KESINAMBUNGAN: {scene['continuity']}\n"
        f"TRANSISI KELUAR: {scene['transition_out']}\n"
        f"AUDIO: {scene['audio_notes']}\n"
        f"CATATAN: {scene['generation_note']}\n"
        f"ARAHAN ASET: {_asset_prompt_block(scene['asset_briefs'][0])}"
    )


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
    for index, scene in enumerate(directed_scenes):
        scene["asset_briefs"] = [_direct_asset_brief(scene, index, content_mode, payload.topic)]
    visual_asset_plan = [asset for scene in directed_scenes for asset in scene["asset_briefs"]]
    scene_blocks = [_scene_prompt_block(scene) for scene in directed_scenes]
    muse_prompt = (
        ("Produksi film drama fiksi berdasarkan screenplay dan dialog. Perankan karakter; jangan mengubah dialog atau menambahkan narator yang menceritakan ulang. Gunakan shot-reverse-shot dan reaksi lawan bicara. "
         if content_mode == "fictional_screenplay" else
         "Buat video faceless dokumenter/naratif berdasarkan narasi dan arahan adegan. Jangan mengubah narasi atau menambah fakta. ")
        + "Ikuti urutan adegan dan pertahankan kesinambungan visual.\n\n"
        f"ARAHAN GLOBAL\n{global_instructions}\n\n"
        f"KANVAS: rasio {canvas['aspect_ratio']}; komposisi {canvas['composition']}; safe zone {canvas['safe_zone']}.\n"
        f"SUBTITLE: mode {subtitle['mode']}; font {subtitle['font']}; warna {subtitle['color']}; "
        f"highlight {subtitle['highlight']}; posisi {subtitle['position']}; maksimal {subtitle['max_lines']} baris.\n"
        f"SCENE-BY-SCENE\n\n" + "\n\n".join(scene_blocks)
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
