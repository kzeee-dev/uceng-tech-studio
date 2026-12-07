from fastapi.testclient import TestClient

from app import main


def test_publishing_item_create_list_and_status_update(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "publishing.db"))
    with TestClient(main.app) as client:
        created = client.post("/api/publishing/items", json={
            "title": "Tips AI Android",
            "platform": "youtube",
            "content_format": "youtube_short",
            "caption": "Draft caption",
            "scheduled_at": "2026-12-10T18:00:00+07:00",
            "status": "draft",
        })
        assert created.status_code == 201
        listed = client.get("/api/publishing/items")
        updated = client.patch(f"/api/publishing/items/{created.json()['id']}", json={"status": "ready"})

    assert listed.status_code == 200
    assert listed.json()["items"][0]["title"] == "Tips AI Android"
    assert updated.status_code == 200
    assert updated.json()["status"] == "ready"


def test_publishing_requires_timezone(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "publishing-time.db"))
    with TestClient(main.app) as client:
        response = client.post("/api/publishing/items", json={
            "title": "Tips AI Android",
            "platform": "facebook",
            "content_format": "facebook_reel",
            "scheduled_at": "2026-12-10T18:00:00",
        })
    assert response.status_code == 422
    assert "zona waktu" in response.json()["detail"]


def test_publishing_update_missing_item(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "publishing-missing.db"))
    with TestClient(main.app) as client:
        response = client.patch("/api/publishing/items/999", json={"status": "ready"})
    assert response.status_code == 404
