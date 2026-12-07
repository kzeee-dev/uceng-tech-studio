import asyncio

from fastapi.testclient import TestClient

from app import main


def test_tts_generates_and_saves_audio(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "tts.db"))
    monkeypatch.setattr(main, "MEDIA_ROOT", tmp_path / "media")

    async def fake_synthesize(text, voice, destination):
        assert text.startswith("Halo")
        assert voice == "id-ID-GadisNeural"
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"fake-mp3")

    monkeypatch.setattr(main, "synthesize_voice", fake_synthesize)
    with TestClient(main.app) as client:
        response = client.post("/api/tts/generate", json={
            "text": "Halo, ini contoh narasi teknologi yang cukup panjang untuk pengujian suara.",
            "voice": "id-ID-GadisNeural",
        })
        listing = client.get("/api/media")

    assert response.status_code == 201
    assert response.json()["media_type"] == "audio"
    assert response.json()["mime_type"] == "audio/mpeg"
    assert listing.json()["items"][0]["original_name"].startswith("voiceover-")


def test_tts_rejects_short_text():
    with TestClient(main.app) as client:
        response = client.post("/api/tts/generate", json={"text": "Terlalu pendek"})
    assert response.status_code == 422


def test_tts_provider_failure_returns_gateway_error(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "tts-fail.db"))
    monkeypatch.setattr(main, "MEDIA_ROOT", tmp_path / "media")

    async def fail_synthesize(text, voice, destination):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(main, "synthesize_voice", fail_synthesize)
    with TestClient(main.app) as client:
        response = client.post("/api/tts/generate", json={
            "text": "Naskah ini cukup panjang untuk mencoba layanan suara.",
        })
    assert response.status_code == 502
    assert "TTS gagal" in response.json()["detail"]
