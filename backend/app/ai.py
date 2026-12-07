from google import genai

from .config import settings


def generate_script(topic: str, content_format: str, duration_seconds: int, tone: str) -> str:
    """Generate an Indonesian faceless-video script using the configured Gemini model."""
    if not settings.gemini_api_key:
        raise RuntimeError("Gemini API key is not configured")

    prompt = f"""Kamu adalah penulis naskah konten teknologi berbahasa Indonesia untuk UCENG TECH STUDIO.
Buat naskah video faceless yang akurat, menarik, mudah dipahami, dan tidak mengarang fakta.
Topik: {topic}
Format: {content_format}
Durasi target: {duration_seconds} detik
Gaya bahasa: {tone}

Susun dengan bagian:
1. Judul kerja
2. Hook pembuka
3. Narasi voice-over lengkap
4. Arahan visual per adegan (tanpa mengandalkan wajah presenter)
5. Teks layar
6. CTA singkat

Jika ada klaim yang perlu diverifikasi, tandai [PERLU VERIFIKASI]. Jangan membuat sumber atau angka palsu.
Tulis dalam bahasa Indonesia yang natural."""

    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
        )
    except Exception as exc:
        raise RuntimeError("Gemini request failed") from exc

    text = (getattr(response, "text", None) or "").strip()
    if not text:
        raise RuntimeError("Gemini returned an empty response")
    return text


def generate_ideas(niche: str, audience: str, count: int = 6) -> list[dict]:
    """Generate editorial ideas, not verified live trends."""
    if not settings.gemini_api_key:
        raise RuntimeError("Gemini API key is not configured")
    prompt = f"""Bertindak sebagai editor strategi konten teknologi Indonesia.
Buat tepat {count} ide konten berdasarkan niche: {niche}
Target penonton: {audience}
PENTING: Ini ide editorial, BUKAN data tren real-time. Jangan mengklaim viral/trending atau menyertakan angka popularitas tanpa sumber.
Keluarkan HANYA JSON array valid. Setiap item memiliki keys:
"title", "angle", "audience", "format" (youtube_short/facebook_reel/youtube_long),
"hook", "validation_note". Gunakan bahasa Indonesia natural."""
    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(model=settings.gemini_model, contents=prompt)
    except Exception as exc:
        raise RuntimeError("Gemini request failed") from exc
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



def generate_storyboard(script_text: str, scene_count: int = 6) -> list[dict]:
    """Turn an approved draft script into editable scene-by-scene production directions."""
    if not settings.gemini_api_key:
        raise RuntimeError("Gemini API key is not configured")
    prompt = f"""Kamu adalah sutradara video faceless teknologi berbahasa Indonesia.
Ubah naskah berikut menjadi tepat {scene_count} adegan storyboard yang bisa diproduksi.
Jangan mengubah fakta dan jangan menambah klaim baru. Jika visual perlu screenshot produk,
tulis agar memakai aset resmi yang harus diperoleh dan diperiksa manual.
Keluarkan HANYA JSON array valid dengan keys:
scene_number (integer), duration_seconds (integer), narration (string),
visual_direction (string), on_screen_text (string), asset_prompt (string).
Durasi tiap adegan 2 sampai 20 detik. Semua teks bahasa Indonesia.
NASKAH:
{script_text}"""
    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(model=settings.gemini_model, contents=prompt)
    except Exception as exc:
        raise RuntimeError("Gemini request failed") from exc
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
        try:
            duration = max(2, min(20, int(scene["duration_seconds"])))
        except (TypeError, ValueError):
            duration = 6
        result.append({
            "scene_number": index,
            "duration_seconds": duration,
            "narration": str(scene["narration"]).strip()[:3000],
            "visual_direction": str(scene["visual_direction"]).strip()[:2000],
            "on_screen_text": str(scene["on_screen_text"]).strip()[:500],
            "asset_prompt": str(scene["asset_prompt"]).strip()[:1200],
        })
    return result
