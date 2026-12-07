from fastapi.testclient import TestClient

from app import main


def test_system_status_reports_capabilities_without_secrets(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "system.db"))
    monkeypatch.setattr(main.settings, "gemini_api_key", "must-not-be-returned")
    monkeypatch.setattr(main.settings, "gemini_model", "test-model")
    monkeypatch.setattr(main, "MEDIA_ROOT", tmp_path / "data" / "media")
    main.MEDIA_ROOT.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(main.shutil, "which", lambda name: None)

    with TestClient(main.app) as client:
        response = client.get("/api/system/status")

    assert response.status_code == 200
    data = response.json()
    assert data["ai_configured"] is True
    assert data["gemini_model"] == "test-model"
    assert data["ffmpeg_available"] is False
    assert "gemini_api_key" not in data
    assert "must-not-be-returned" not in response.text
