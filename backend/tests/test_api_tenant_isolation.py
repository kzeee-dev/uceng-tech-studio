from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.auth import AuthenticatedUser


def test_api_requires_login_and_isolates_two_accounts(tmp_path, monkeypatch):
    user_a = str(uuid4())
    user_b = str(uuid4())
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "owner.db"))

    def fake_auth(authorization):
        if authorization == "Bearer account-a":
            return AuthenticatedUser(id=user_a)
        if authorization == "Bearer account-b":
            return AuthenticatedUser(id=user_b)
        raise HTTPException(status_code=401, detail="Login diperlukan.")

    monkeypatch.setattr(main, "get_current_user", fake_auth)

    with TestClient(main.app) as client:
        anonymous = client.get("/api/scripts")
        assert anonymous.status_code == 401

        created = client.post(
            "/api/scripts",
            headers={"Authorization": "Bearer account-a"},
            json={
                "topic": "Konten teknologi untuk pengujian isolasi",
                "content_format": "youtube_short",
                "duration_seconds": 60,
                "tone": "informatif dan santai",
                "script": "Ini adalah naskah pengujian akun A.",
            },
        )
        assert created.status_code == 201

        account_a = client.get("/api/scripts", headers={"Authorization": "Bearer account-a"})
        account_b = client.get("/api/scripts", headers={"Authorization": "Bearer account-b"})
        assert account_a.status_code == 200
        assert len(account_a.json()["items"]) == 1
        assert account_b.status_code == 200
        assert account_b.json()["items"] == []

        public_health = client.get("/api/health")
        assert public_health.status_code == 200
