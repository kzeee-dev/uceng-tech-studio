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
