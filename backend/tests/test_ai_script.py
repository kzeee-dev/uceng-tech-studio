from fastapi.testclient import TestClient

from app import main


def test_script_requires_gemini_key(monkeypatch):
    monkeypatch.setattr(main.settings, "gemini_api_key", "")
    with TestClient(main.app) as client:
        response = client.post("/api/ai/script", json={"topic": "Fitur AI di Android"})
    assert response.status_code == 503
    assert "belum dikonfigurasi" in response.json()["detail"]


def test_script_endpoint_returns_generated_text(monkeypatch):
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(main.settings, "gemini_model", "test-model")
    monkeypatch.setattr(main, "generate_script", lambda **kwargs: "Hook\nNarasi\nCTA")
    with TestClient(main.app) as client:
        response = client.post(
            "/api/ai/script",
            json={
                "topic": "Fitur AI di Android",
                "content_format": "youtube_short",
                "duration_seconds": 45,
                "tone": "santai",
            },
        )
    assert response.status_code == 200
    assert response.json() == {"script": "Hook\nNarasi\nCTA", "model": "test-model"}


def test_script_endpoint_validates_topic_length():
    with TestClient(main.app) as client:
        response = client.post("/api/ai/script", json={"topic": "AI"})
    assert response.status_code == 422
