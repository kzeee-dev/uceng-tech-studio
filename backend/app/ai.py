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
