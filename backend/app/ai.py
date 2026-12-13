import logging
import time

from google import genai

from .config import settings
from .content_intent import detect_content_mode, estimate_spoken_duration


def _gemini_failure(exc: Exception) -> RuntimeError:
    detail = str(exc).strip() or "provider tidak memberikan detail"
    if settings.gemini_api_key:
        detail = detail.replace(settings.gemini_api_key, "[REDACTED]")
    detail = " ".join(detail.split())[:400]
    logging.getLogger(__name__).error("Gemini API error [%s]: %s", type(exc).__name__, detail)
    return RuntimeError(f"Gemini gagal ({type(exc).__name__}): {detail}")


def _generate_content(prompt: str):
    """Call Gemini with bounded retries for temporary provider failures."""
    for attempt in range(3):
        try:
            client = genai.Client(api_key=settings.gemini_api_key)
            return client.models.generate_content(model=settings.gemini_model, contents=prompt)
        except Exception as exc:
            raw_status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            try:
                status = int(raw_status) if raw_status is not None else None
            except (TypeError, ValueError):
                status = None
            if status not in {429, 500, 502, 503, 504}:
                raise _gemini_failure(exc) from exc
            if attempt == 2:
                raise _gemini_failure(exc) from exc
            logging.getLogger(__name__).warning(
                "Gemini temporary error HTTP %s; retry %s/2", status, attempt + 1
            )
            time.sleep(1.5 * (2 ** attempt))


def generate_script(topic: str, content_format: str, duration_seconds: int, tone: str) -> str:
    """Generate an Indonesian faceless-video script using the configured Gemini model."""
    if not settings.gemini_api_key:
        raise RuntimeError("Gemini API key is not configured")

    content_mode = detect_content_mode(topic)
    if content_mode == "fictional_screenplay":
        mode_instruction = """MODE PRODUKSI: FILM DRAMA FIKSI / SCREENPLAY.
Jangan menulis dokumenter, analisis, recap, esai, atau narasi voice-over yang menceritakan seluruh kejadian.
Tulis skenario drama fiksi orisinal berbahasa Indonesia yang dimainkan karakter.
Wajib ada daftar karakter konsisten, lokasi/waktu tiap scene, aksi dan blocking, ekspresi/reaksi, serta dialog langsung dengan format NAMA TOKOH: "ucapan".
Setiap adegan percakapan harus memiliki minimal dua giliran dialog antarkarakter. Jangan mengganti dialog menjadi kalimat narator.
Narasi deskriptif hanya untuk aksi, suasana, dan petunjuk akting. Konflik berkembang melalui percakapan, tindakan, pilihan, dan konsekuensi.
Jaga kontinuitas nama, penampilan, kostum, lokasi, waktu, dan properti. Gunakan karakter dan cerita rekaan orisinal, bukan menyalin tokoh, dialog, atau adegan spesifik karya berhak cipta.
Struktur: judul, logline, daftar karakter, screenplay scene-by-scene (INT./EXT., waktu, aksi, dialog), dan catatan produksi. Jangan menambahkan CTA YouTube ke dalam cerita."""
    else:
        mode_instruction = """MODE PRODUKSI: VIDEO FACELESS NARATIF / DOKUMENTER.
Tulis hook, narasi voice-over lengkap, arahan visual per adegan, teks layar, dan CTA. Jangan membuat dialog fiksi seolah-olah kutipan nyata.
Bedakan fakta terverifikasi, interpretasi, dan rekonstruksi. Tandai klaim yang perlu diverifikasi."""
    prompt = f"""Kamu adalah penulis konten profesional berbahasa Indonesia untuk brand UCENG TECH STUDIO.
Tugas utamamu adalah menulis naskah yang setia pada brief pengguna, akurat, menarik, mudah dipahami, dan tidak mengarang fakta.

ATURAN PRIORITAS TOPIK (WAJIB):
- Topik pengguna adalah instruksi editorial utama dan harus dipertahankan apa adanya.
- Bahas topik sesuai makna dan sudut pandang yang diminta pengguna. Jangan mengganti, mempersempit, memperluas, atau mengalihkan topik secara sepihak.
- Jangan memaksa setiap topik menjadi topik teknologi. UCENG TECH STUDIO adalah identitas brand, bukan batasan bahwa semua naskah harus membahas teknologi.
- Jika topik berupa hiburan, drama Korea, film, olahraga, sejarah, budaya, atau bidang lain, bahas bidang tersebut secara langsung sesuai brief; jangan otomatis menghubungkannya dengan teknologi, VFX, AI, atau tema lain.
- Sudut pandang teknologi hanya boleh digunakan jika memang diminta atau secara jelas merupakan bagian dari topik pengguna.
- Jangan membuka jawaban dengan penolakan, koreksi niche, atau saran mengubah topik. Langsung kerjakan brief.
- Identitas brand hanya memandu kualitas, kejelasan, profesionalitas, dan konsistensi penyajian; tidak boleh mengalahkan topik, format, atau maksud pengguna.

{mode_instruction}

BRIEF PENGGUNA:
Topik (pertahankan persis): {topic}
Format: {content_format}
Durasi target: {duration_seconds} detik
Gaya bahasa: {tone}

Buat naskah substansial dan proporsional dengan durasi target. Jika mode screenplay, gunakan format skenario dan dialog sesuai aturan mode di atas; hitung durasi dari dialog dan aksi yang realistis. Jika mode dokumenter/naratif, susun judul, hook, narasi voice-over lengkap, arahan visual per adegan, teks layar, dan CTA.

Jika ada klaim yang perlu diverifikasi, tandai [PERLU VERIFIKASI]. Jangan membuat sumber, kutipan, angka, atau fakta palsu.
Tulis dalam bahasa Indonesia yang natural."""

    response = _generate_content(prompt)

    text = (getattr(response, "text", None) or "").strip()
    if not text:
        raise RuntimeError("Gemini returned an empty response")
    return text


def generate_ideas(niche: str, audience: str, count: int = 6) -> list[dict]:
    """Generate editorial ideas, not verified live trends."""
    if not settings.gemini_api_key:
        raise RuntimeError("Gemini API key is not configured")
    prompt = f"""Bertindak sebagai editor strategi konten lintas niche berbahasa Indonesia.
Buat tepat {count} ide konten berdasarkan niche/topik yang dipilih pengguna: {niche}
Target penonton: {audience}
Pertahankan niche pengguna; jangan mengalihkannya ke teknologi atau bidang lain. Sesuaikan sudut, format, dan gaya ide dengan bidang tersebut.
PENTING: Ini ide editorial, BUKAN data tren real-time. Jangan mengklaim viral/trending atau menyertakan angka popularitas tanpa sumber.
Keluarkan HANYA JSON array valid. Setiap item memiliki keys:
"title", "angle", "audience", "format" (youtube_short/facebook_reel/youtube_long),
"hook", "validation_note". Gunakan bahasa Indonesia natural."""
    response = _generate_content(prompt)
    raw = (getattr(response, "text", None) or "").strip()
    if not raw:
        raise RuntimeError("Gemini returned an empty response")
    import json
    cleaned = raw
    if cleaned.startswith(chr(96) * 3):
        cleaned = cleaned.split("\\n", 1)[-1].removesuffix(chr(96) * 3).strip()
    try:
        ideas = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Gemini returned invalid idea data") from exc
    if not isinstance(ideas, list) or not ideas:
        raise RuntimeError("Gemini returned no ideas")
    required = {"title", "angle", "audience", "format", "hook", "validation_note"}
    valid = []
    for idea in ideas[:count]:
        if not isinstance(idea, dict) or not required.issubset(idea):
            continue
        if idea["format"] not in {"youtube_short", "facebook_reel", "youtube_long"}:
            idea["format"] = "youtube_short"
        valid.append({key: str(idea[key]).strip()[:1200] for key in required})
    if not valid:
        raise RuntimeError("Gemini idea data did not match the expected structure")
    return valid



def generate_storyboard(script_text: str, scene_count: int = 6, topic: str = "") -> list[dict]:
    """Turn a draft into documentary scenes or dialogue-led screenplay scenes."""
    if not settings.gemini_api_key:
        raise RuntimeError("Gemini API key is not configured")
    content_mode = detect_content_mode(topic, script_text)
    if content_mode == "fictional_screenplay":
        mode_instruction = """MODE SCREENPLAY FIKSI. Pecah skenario menjadi tepat jumlah scene.
Setiap item JSON wajib memiliki scene_number, duration_seconds, narration (string kosong; screenplay tidak memakai narator atau voice-over), dialogue_turns (array objek speaker, line, delivery), character_actions (blocking, ekspresi, reaksi), visual_direction, on_screen_text, asset_prompt, character_profiles, location_continuity, costume_props, dan shot_list.
character_profiles: array karakter yang muncul dengan field character_id stabil, name, role, appearance (wajah, rambut, usia dewasa perkiraan, ciri khas), voice_and_performance, distinctive_details. Ulangi profil yang sama secara konsisten pada scene tempat karakter muncul; jangan mengganti identitas atau ciri.
location_continuity: object dengan location_id stabil, name, interior_exterior, time_and_weather, set_details, lighting, transition_from_previous, transition_reason. Jika lokasi berubah dari scene sebelumnya, jelaskan perpindahan dan alasan dramatiknya; jika masih satu kompleks/lokasi, gunakan location_id yang sama. Pakai location_id yang sama jika kembali ke lokasi yang sama; buat ID baru hanya jika lokasi benar-benar berubah. Perpindahan lokasi harus memiliki motivasi/transisi cerita.
costume_props: array objek character, costume, props, continuity_notes. Pertahankan pakaian dan properti antar-scene; catat perubahan hanya jika terjadi di dalam cerita.
shot_list: array urutan shot spesifik dengan shot, framing, subject, camera, purpose. Untuk dialog gunakan master two-shot, coverage pembicara, reverse angle, dan reaction shot lawan bicara; setiap shot harus melayani dialog/aksi scene ini, bukan template kosong.
Scene percakapan memiliki minimal dua giliran dialog antarkarakter. Semua dialogue_turns adalah ucapan yang terdengar langsung oleh karakter lain; jangan tulis suara batin, monolog internal, narator, atau voice-over. Jangan mengubah atau menceritakan ulang dialog. Aksi deskriptif hanya untuk blocking, ekspresi, dan petunjuk kamera.
Gunakan karakter rekaan dan pertahankan kontinuitas karakter, kostum, lokasi, waktu, properti, arah cahaya, dan geografi ruang. Jangan meniru adegan atau tokoh serial yang ada.
Durasi realistis: dialog sekitar 130 kata/menit ditambah jeda dan aksi. Jangan memadatkan dialog panjang ke 2-20 detik; scene boleh sampai 300 detik."""
    else:
        mode_instruction = """MODE DOKUMENTER / ANALISIS / FACELESS NARATIF. Setiap item JSON wajib memiliki scene_number, duration_seconds, narration, dialogue_turns (array kosong), character_actions (string), visual_direction, on_screen_text, asset_prompt.
Narasi dibagi utuh sesuai alur dan durasi. Visual harus spesifik menggambarkan isi bagian narasi. Screen recording hanya bila benar-benar menjelaskan software. Arsip hanya bila konteks historis dan arsip relevan."""
    prompt = f"""Kamu sutradara dan editor storyboard profesional berbahasa Indonesia.
{mode_instruction}
Keluarkan HANYA JSON array valid dengan tepat {scene_count} scene. Semua teks bahasa Indonesia.
Topik: {topic or 'tidak disediakan'}
NASKAH:
{script_text}"""
    response = _generate_content(prompt)
    raw = (getattr(response, "text", None) or "").strip()
    if not raw:
        raise RuntimeError("Gemini returned an empty storyboard")
    import json
    import re
    cleaned = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", raw, flags=re.IGNORECASE).strip()
    try:
        scenes = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Gemini returned invalid storyboard data") from exc
    required = {"scene_number", "duration_seconds", "narration", "visual_direction", "on_screen_text", "asset_prompt"}
    if not isinstance(scenes, list) or len(scenes) != scene_count:
        raise RuntimeError("Gemini storyboard scene count was invalid")
    result = []
    for index, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict) or not required.issubset(scene):
            raise RuntimeError("Gemini storyboard fields were incomplete")
        dialogues = scene.get("dialogue_turns", [])
        if not isinstance(dialogues, list):
            raise RuntimeError("Gemini screenplay dialogue_turns must be an array")
        normalized_dialogues = []
        for turn in dialogues:
            if not isinstance(turn, dict) or not str(turn.get("speaker", "")).strip() or not str(turn.get("line", "")).strip():
                raise RuntimeError("Gemini returned an invalid dialogue turn")
            normalized_dialogues.append({"speaker": str(turn["speaker"]).strip()[:100], "line": str(turn["line"]).strip()[:1200], "delivery": str(turn.get("delivery", "")).strip()[:300]})
        def normalize_records(value, fields, limit, item_limit):
            if not isinstance(value, list):
                return []
            normalized = []
            for item in value[:item_limit]:
                if not isinstance(item, dict):
                    continue
                normalized.append({key: str(item.get(key, "") or "").strip()[:max_len] for key, max_len in fields.items()})
            return normalized
        character_profiles = normalize_records(scene.get("character_profiles", []), {
            "character_id": 100, "name": 100, "role": 240, "appearance": 500,
            "voice_and_performance": 400, "distinctive_details": 400,
        }, 500, 30)
        location_raw = scene.get("location_continuity", {})
        location_continuity = ({key: str(location_raw.get(key, "") or "").strip()[:limit] for key, limit in {
            "location_id": 100, "name": 180, "interior_exterior": 80, "time_and_weather": 180,
            "set_details": 500, "lighting": 300, "transition_from_previous": 300, "transition_reason": 300,
        }.items()} if isinstance(location_raw, dict) else {})
        costume_props = normalize_records(scene.get("costume_props", []), {
            "character": 100, "costume": 500, "props": 500, "continuity_notes": 500,
        }, 500, 40)
        shot_list = normalize_records(scene.get("shot_list", []), {
            "shot": 100, "framing": 160, "subject": 120, "camera": 160, "purpose": 300,
        }, 500, 80)
        try:
            duration = max(2, min(300, int(scene["duration_seconds"])))
        except (TypeError, ValueError):
            duration = 10
        narration = str(scene["narration"]).strip()[:5000]
        spoken_text = " ".join(turn["line"] for turn in normalized_dialogues) if normalized_dialogues else narration
        if spoken_text:
            duration = max(duration, min(300, estimate_spoken_duration(spoken_text) + 3))
        if content_mode == "fictional_screenplay" and not narration and not normalized_dialogues:
            raise RuntimeError("Screenplay scene must contain dialogue or narration.")
        result.append({
            "scene_number": index, "duration_seconds": duration, "narration": narration,
            "dialogue_turns": normalized_dialogues,
            "character_actions": str(scene.get("character_actions", "")).strip()[:3000],
            "visual_direction": str(scene["visual_direction"]).strip()[:3000],
            "on_screen_text": str(scene["on_screen_text"]).strip()[:500],
            "asset_prompt": str(scene["asset_prompt"]).strip()[:1600], "content_mode": content_mode,
            "character_profiles": character_profiles, "location_continuity": location_continuity,
            "costume_props": costume_props, "shot_list": shot_list,
        })
    return result


def generate_publishing_pack(script_text: str, platform: str, content_format: str) -> dict:
    """Generate platform-specific publishing metadata based only on the supplied script."""
    if not settings.gemini_api_key:
        raise RuntimeError("Gemini API key is not configured")
    platform_name = "YouTube" if platform == "youtube" else "Facebook"
    prompt = f"""Kamu adalah editor distribusi konten profesional UCENG TECH STUDIO untuk berbagai niche.
Tentukan kategori dan konteks dari naskah, lalu buat metadata yang benar-benar relevan dengan isi tersebut. Jangan mengubah niche naskah menjadi teknologi dan jangan menambahkan istilah teknologi jika tidak relevan.
Buat paket metadata publikasi untuk platform {platform_name}, format {content_format}.
Gunakan HANYA informasi yang ada di naskah. Jangan menambah klaim, angka, tautan, atau sumber yang tidak disebutkan.
Bahasa Indonesia natural, tidak clickbait menyesatkan, judul jelas dan menarik.
Keluarkan HANYA satu JSON object valid dengan keys:
"title" (maksimal 100 karakter),
"description" (deskripsi platform maksimal 3000 karakter),
"caption" (caption pendek maksimal 1500 karakter),
"hashtags" (array 3-8 hashtag tanpa spasi),
"tags" (array 5-15 kata kunci),
"thumbnail_prompt" (arahan visual thumbnail faceless tanpa teks kecil),
"pinned_comment" (komentar pin yang mengajak diskusi tanpa klaim baru),
"cta" (ajakan bertindak singkat).
NASKAH:
{script_text}"""
    response = _generate_content(prompt)
    raw = (getattr(response, "text", None) or "").strip()
    if not raw:
        raise RuntimeError("Gemini returned an empty publishing pack")
    import json
    import re
    cleaned = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", raw, flags=re.IGNORECASE).strip()
    try:
        pack = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Gemini returned invalid publishing metadata") from exc
    required = {"title", "description", "caption", "hashtags", "tags", "thumbnail_prompt", "pinned_comment", "cta"}
    if not isinstance(pack, dict) or not required.issubset(pack):
        raise RuntimeError("Gemini publishing metadata fields were incomplete")
    if not isinstance(pack["hashtags"], list) or not isinstance(pack["tags"], list):
        raise RuntimeError("Gemini hashtags or tags were invalid")
    hashtags = [str(value).strip().replace(" ", "")[:60] for value in pack["hashtags"][:8] if str(value).strip()]
    tags = [str(value).strip()[:80] for value in pack["tags"][:15] if str(value).strip()]
    if len(hashtags) < 3 or len(tags) < 5:
        raise RuntimeError("Gemini returned too few hashtags or tags")
    return {
        "title": str(pack["title"]).strip()[:100],
        "description": str(pack["description"]).strip()[:3000],
        "caption": str(pack["caption"]).strip()[:1500],
        "hashtags": hashtags,
        "tags": tags,
        "thumbnail_prompt": str(pack["thumbnail_prompt"]).strip()[:1200],
        "pinned_comment": str(pack["pinned_comment"]).strip()[:600],
        "cta": str(pack["cta"]).strip()[:300],
        "platform": platform,
        "content_format": content_format,
    }
