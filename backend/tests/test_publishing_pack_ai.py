from types import SimpleNamespace

from app import ai, main


def test_generate_publishing_pack_parses_platform_metadata(monkeypatch):
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    payload = {
        "title": "Cara Memakai AI dengan Aman",
        "description": "Panduan dasar berdasarkan naskah.",
        "caption": "Sudah pernah mencoba AI?",
        "hashtags": ["#Teknologi", "#AI", "#Tips"],
        "tags": ["teknologi", "AI", "tutorial", "aplikasi", "tips"],
        "thumbnail_prompt": "Smartphone dengan ikon AI, gaya editorial.",
        "pinned_comment": "Fitur apa yang ingin kamu coba?",
        "cta": "Ikuti untuk tips teknologi.",
    }

    class FakeModels:
        def generate_content(self, **kwargs):
            return SimpleNamespace(text=__import__("json").dumps(payload))

    class FakeClient:
        def __init__(self, api_key):
            self.models = FakeModels()

    monkeypatch.setattr(ai.genai, "Client", FakeClient)
    result = ai.generate_publishing_pack("Naskah singkat tentang AI.", "youtube", "youtube_short")

    assert result["title"] == payload["title"]
    assert result["hashtags"] == payload["hashtags"]
    assert result["platform"] == "youtube"
    assert result["content_format"] == "youtube_short"


def test_publishing_pack_prompt_is_cross_niche(monkeypatch):
    monkeypatch.setattr(ai.settings, "gemini_api_key", "test-key")
    captured = {}
    payload = {
        "title": "Kisah Drama Korea",
        "description": "Ulasan drama.",
        "caption": "Drama ini menarik.",
        "hashtags": ["#Drakor", "#DramaKorea", "#Ulasan"],
        "tags": ["drakor", "drama Korea", "ulasan", "serial", "hiburan"],
        "thumbnail_prompt": "Adegan sinematik drama Korea.",
        "pinned_comment": "Apa pendapatmu?",
        "cta": "Ikuti ulasan berikutnya."
    }

    def fake_generate_content(prompt):
        captured["prompt"] = prompt
        return SimpleNamespace(text=__import__("json").dumps(payload))

    monkeypatch.setattr(ai, "_generate_content", fake_generate_content)
    result = ai.generate_publishing_pack(
        "Naskah ulasan drama Korea.", "youtube", "youtube_long"
    )

    assert result["title"] == payload["title"]
    assert "berbagai niche" in captured["prompt"]
    assert "Jangan mengubah niche naskah menjadi teknologi" in captured["prompt"]
