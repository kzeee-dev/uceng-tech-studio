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


def test_save_and_list_generated_scripts(monkeypatch, tmp_path):
    database_path = tmp_path / "scripts-test.db"
    monkeypatch.setattr(main.settings, "database_path", str(database_path))
    payload = {
        "topic": "Fitur AI Android",
        "content_format": "youtube_short",
        "duration_seconds": 60,
        "tone": "santai",
        "script": "Hook\\nNarasi\\nCTA",
    }
    with TestClient(main.app) as client:
        saved = client.post("/api/scripts", json=payload)
        listed = client.get("/api/scripts")
    assert saved.status_code == 201
    assert saved.json()["topic"] == payload["topic"]
    assert saved.json()["script_text"] == payload["script"]
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1
    assert listed.json()["items"][0]["id"] == saved.json()["id"]


def test_ai_ideas_requires_key(monkeypatch):
    monkeypatch.setattr(main.settings, "gemini_api_key", "")
    with TestClient(main.app) as client:
        response = client.post("/api/ai/ideas", json={"niche": "aplikasi AI"})
    assert response.status_code == 503


def test_generate_and_list_ai_ideas(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(main.settings, "gemini_model", "test-model")
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "ideas.db"))
    sample = [{"title": "AI di Android", "angle": "Fitur tersembunyi", "audience": "Pengguna Android",
               "format": "youtube_short", "hook": "Coba fitur ini", "validation_note": "Cek versi OS"}]
    monkeypatch.setattr(main, "generate_ideas", lambda *args: sample)
    with TestClient(main.app) as client:
        response = client.post("/api/ai/ideas", json={"niche": "aplikasi AI"})
        listed = client.get("/api/ideas")
    assert response.status_code == 200
    assert response.json()["kind"] == "ai_ideas_not_live_trends"
    assert response.json()["items"][0]["title"] == "AI di Android"
    assert listed.json()["items"][0]["title"] == "AI di Android"


def test_research_sources_can_be_saved_and_listed(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "research.db"))
    with TestClient(main.app) as client:
        saved = client.post("/api/research/sources", json={
            "title": "Dokumentasi Android", "source_url": "https://developer.android.com/",
            "notes": "Periksa versi API dan tanggal rilis."
        })
        listed = client.get("/api/research/sources")
    assert saved.status_code == 201
    assert saved.json()["verification_status"] == "unverified"
    assert listed.json()["items"][0]["title"] == "Dokumentasi Android"


def test_research_source_rejects_invalid_url():
    with TestClient(main.app) as client:
        response = client.post("/api/research/sources", json={
            "title": "Sumber tidak valid", "source_url": "not-a-url"
        })
    assert response.status_code == 422



def test_storyboard_requires_gemini_key(monkeypatch):
    monkeypatch.setattr(main.settings, "gemini_api_key", "")
    with TestClient(main.app) as client:
        response = client.post("/api/ai/storyboard", json={
            "title": "Fitur AI Android", "script_text": "Naskah video yang cukup panjang untuk diuji."
        })
    assert response.status_code == 503


def test_storyboard_generation_is_saved_and_listed(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "storyboard.db"))
    scenes = [
        {"scene_number": i, "duration_seconds": 6, "narration": f"Narasi {i}",
         "visual_direction": f"Visual {i}", "on_screen_text": f"Teks {i}",
         "asset_prompt": f"Aset {i}"}
        for i in range(1, 4)
    ]
    monkeypatch.setattr(main, "generate_storyboard", lambda script_text, scene_count: scenes)
    with TestClient(main.app) as client:
        response = client.post("/api/ai/storyboard", json={
            "title": "Fitur AI Android", "script_text": "Naskah video yang cukup panjang untuk dibuat storyboard.",
            "scene_count": 3
        })
        listed = client.get("/api/storyboards")
    assert response.status_code == 201
    assert len(response.json()["scenes"]) == 3
    assert listed.status_code == 200
    assert listed.json()["items"][0]["title"] == "Fitur AI Android"
