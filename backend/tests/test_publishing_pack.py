from fastapi.testclient import TestClient

from app import main


def _seed_script(tmp_path, monkeypatch):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "packs.db"))
    main.initialize_database()
    with main.database_connection() as conn:
        conn.execute(
            """INSERT INTO generated_scripts
            (title, topic, content_format, duration_seconds, tone, script_text)
            VALUES ('Cara memakai AI', 'Cara memakai AI', 'youtube_short', 60, 'santai', 'Naskah teknologi Indonesia untuk contoh.')"""
        )


def test_publishing_pack_requires_gemini(monkeypatch, tmp_path):
    _seed_script(tmp_path, monkeypatch)
    monkeypatch.setattr(main.settings, "gemini_api_key", "")
    with TestClient(main.app) as client:
        response = client.post("/api/ai/publishing-pack", json={"script_id": 1, "platform": "youtube"})
    assert response.status_code == 503


def test_publishing_pack_generates_and_persists(monkeypatch, tmp_path):
    _seed_script(tmp_path, monkeypatch)
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    expected = {
        "title": "Cara Memakai AI",
        "description": "Penjelasan singkat.",
        "caption": "Sudah pernah mencoba?",
        "hashtags": ["#Teknologi", "#AI", "#Indonesia"],
        "tags": ["teknologi", "AI", "aplikasi", "tutorial", "Indonesia"],
        "thumbnail_prompt": "Ilustrasi smartphone dan simbol AI.",
        "pinned_comment": "Fitur apa yang paling berguna?",
        "cta": "Ikuti untuk tips teknologi.",
        "platform": "youtube",
        "content_format": "youtube_short",
    }
    monkeypatch.setattr(main, "generate_publishing_pack", lambda script, platform, content_format: expected)
    with TestClient(main.app) as client:
        response = client.post("/api/ai/publishing-pack", json={"script_id": 1, "platform": "youtube"})
        listing = client.get("/api/publishing/packs")
    assert response.status_code == 201
    assert response.json()["pack"] == expected
    assert listing.json()["items"][0]["pack"]["title"] == "Cara Memakai AI"


def test_publishing_pack_404_for_missing_script(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "missing.db"))
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    with TestClient(main.app) as client:
        response = client.post("/api/ai/publishing-pack", json={"script_id": 999, "platform": "facebook"})
    assert response.status_code == 404
