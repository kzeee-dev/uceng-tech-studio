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
    assert response.json() == {"script": "Hook\nNarasi\nCTA", "model": "test-model", "content_mode": "faceless_narrative"}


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
    monkeypatch.setattr(main, "generate_storyboard", lambda script_text, scene_count, topic="": scenes)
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



def test_media_upload_list_and_download(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "media.db"))
    monkeypatch.setattr(main, "MEDIA_ROOT", tmp_path / "media")
    with TestClient(main.app) as client:
        uploaded = client.post("/api/media", files={"file": ("cover.png", b"fake-image-bytes", "image/png")})
        listed = client.get("/api/media")
        downloaded = client.get(f"/api/media/{uploaded.json()['id']}/file")
    assert uploaded.status_code == 201
    assert uploaded.json()["media_type"] == "image"
    assert listed.status_code == 200
    assert listed.json()["items"][0]["original_name"] == "cover.png"
    assert downloaded.status_code == 200
    assert downloaded.content == b"fake-image-bytes"


def test_media_upload_rejects_unsupported_extension(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "media-invalid.db"))
    with TestClient(main.app) as client:
        response = client.post("/api/media", files={"file": ("payload.exe", b"not-safe", "application/octet-stream")})
    assert response.status_code == 415

def test_generate_script_prompt_preserves_user_topic_and_does_not_force_technology(monkeypatch):
    from types import SimpleNamespace
    from app import ai

    monkeypatch.setattr(ai.settings, "gemini_api_key", "test-key")
    captured = {}

    def fake_generate_content(prompt):
        captured["prompt"] = prompt
        return SimpleNamespace(text="Judul\\nNarasi\\nCTA")

    monkeypatch.setattr(ai, "_generate_content", fake_generate_content)
    topic = "Sejarah perkembangan drama Korea dari masa ke masa"
    result = ai.generate_script(topic, "youtube_long", 1800, "hangat dan informatif")

    assert result == "Judul\\nNarasi\\nCTA"
    assert f"Topik (pertahankan persis): {topic}" in captured["prompt"]
    assert "Jangan memaksa setiap topik menjadi topik teknologi" in captured["prompt"]
    assert "Sudut pandang teknologi hanya boleh digunakan jika memang diminta" in captured["prompt"]
    assert "Jangan membuka jawaban dengan penolakan" in captured["prompt"]


def test_generate_ideas_prompt_preserves_any_user_niche(monkeypatch):
    from types import SimpleNamespace
    from app import ai

    monkeypatch.setattr(ai.settings, "gemini_api_key", "test-key")
    captured = {}

    def fake_generate_content(prompt):
        captured["prompt"] = prompt
        return SimpleNamespace(text='[{"title":"Drama Korea","angle":"Alur cerita","audience":"Penggemar drakor","format":"youtube_long","hook":"Kenapa kisah ini menarik?","validation_note":"Periksa fakta"}]')

    monkeypatch.setattr(ai, "_generate_content", fake_generate_content)
    ai.generate_ideas("drakor dan drama Korea", "penggemar drakor", 3)

    assert "editor strategi konten lintas niche" in captured["prompt"]
    assert "drakor dan drama Korea" in captured["prompt"]
    assert "jangan mengalihkannya ke teknologi" in captured["prompt"]


def test_storyboard_prompt_adapts_visuals_to_script_topic(monkeypatch):
    from types import SimpleNamespace
    from app import ai
    import json

    monkeypatch.setattr(ai.settings, "gemini_api_key", "test-key")
    captured = {}
    scenes = [{
        "scene_number": i, "duration_seconds": 6, "narration": "Narasi",
        "visual_direction": "Adegan relevan", "on_screen_text": "Teks",
        "asset_prompt": "Visual"
    } for i in range(1, 4)]

    def fake_generate_content(prompt):
        captured["prompt"] = prompt
        return SimpleNamespace(text=json.dumps(scenes))

    monkeypatch.setattr(ai, "_generate_content", fake_generate_content)
    ai.generate_storyboard("Naskah tentang perjalanan tokoh dalam drama Korea.", 3)

    assert "sutradara dan editor storyboard profesional" in captured["prompt"]
    assert "Screen recording hanya bila benar-benar menjelaskan software" in captured["prompt"]
    assert "drama Korea" in captured["prompt"]
