from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import main
from app.auth import AuthenticatedUser
from app.config import settings


def test_media_storage_quota_is_enforced_per_account(monkeypatch, tmp_path):
    account_a = str(uuid4())
    account_b = str(uuid4())
    mp4_header = bytes.fromhex("000000186674797069736f6d")

    def fake_auth(authorization):
        if authorization == "Bearer quota-a":
            return AuthenticatedUser(id=account_a, email="quota-a@example.invalid")
        if authorization == "Bearer quota-b":
            return AuthenticatedUser(id=account_b, email="quota-b@example.invalid")
        raise HTTPException(status_code=401, detail="Login diperlukan.")

    monkeypatch.setattr(main, "get_current_user", fake_auth)
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "quota.db"))
    monkeypatch.setattr(settings, "database_url", "")
    monkeypatch.setattr(settings, "media_storage_quota_bytes", 20)
    monkeypatch.setattr(main, "MEDIA_ROOT", tmp_path / "media")
    headers_a = {"Authorization": "Bearer quota-a"}
    headers_b = {"Authorization": "Bearer quota-b"}

    with TestClient(main.app) as client:
        first = client.post(
            "/api/media",
            headers=headers_a,
            files={"file": ("first.mp4", mp4_header, "video/mp4")},
        )
        assert first.status_code == 201
        assert first.json()["upload_status"] == "ready"

        over_quota = client.post(
            "/api/media",
            headers=headers_a,
            files={"file": ("second.mp4", mp4_header + b"123456789", "video/mp4")},
        )
        assert over_quota.status_code == 413
        assert "Kuota penyimpanan" in over_quota.json()["detail"]

        # The same quota is independent for a second authenticated tenant.
        account_b_upload = client.post(
            "/api/media",
            headers=headers_b,
            files={"file": ("b.mp4", mp4_header + b"12345678", "video/mp4")},
        )
        assert account_b_upload.status_code == 201
        assert len(client.get("/api/media", headers=headers_a).json()["items"]) == 1
        assert len(client.get("/api/media", headers=headers_b).json()["items"]) == 1



def test_media_upload_rejects_spoofed_content_before_quota_reservation(monkeypatch, tmp_path):
    account_id = str(uuid4())

    def fake_auth(authorization):
        if authorization == "Bearer quota-test":
            return AuthenticatedUser(id=account_id, email="quota-test@example.invalid")
        raise HTTPException(status_code=401, detail="Login diperlukan.")

    monkeypatch.setattr(main, "get_current_user", fake_auth)
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "signature.db"))
    monkeypatch.setattr(settings, "database_url", "")
    monkeypatch.setattr(main, "MEDIA_ROOT", tmp_path / "media")

    with TestClient(main.app) as client:
        response = client.post(
            "/api/media",
            headers={"Authorization": "Bearer quota-test"},
            files={"file": ("spoofed.mp4", bytes.fromhex("89504e470d0a1a0a") + b"not a video", "video/mp4")},
        )
        listed = client.get("/api/media", headers={"Authorization": "Bearer quota-test"})

    assert response.status_code == 415
    assert listed.status_code == 200
    assert listed.json()["items"] == []
