from fastapi.testclient import TestClient

from app import main


def test_dashboard_returns_live_workspace_metrics(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "dashboard.db"))
    with TestClient(main.app) as client:
        response = client.get("/api/dashboard")

    assert response.status_code == 200
    data = response.json()
    assert data["saved_scripts"] == 0
    assert data["trend_ideas"] == 0
    assert data["video_assets"] == 0
    assert data["completed_renders"] == 0
    assert data["publishing_items"] == 0
