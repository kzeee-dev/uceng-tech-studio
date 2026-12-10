from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import main
from app.auth import AuthenticatedUser
from app.config import settings


def test_concurrent_render_cap_is_enforced_per_tenant(monkeypatch, tmp_path):
    account_a, account_b = str(uuid4()), str(uuid4())

    def fake_auth(authorization):
        if authorization == "Bearer render-a":
            return AuthenticatedUser(id=account_a)
        if authorization == "Bearer render-b":
            return AuthenticatedUser(id=account_b)
        raise HTTPException(status_code=401, detail="Login diperlukan.")

    monkeypatch.setattr(main, "get_current_user", fake_auth)
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "render-cap.db"))
    monkeypatch.setattr(settings, "database_url", "")
    monkeypatch.setattr(settings, "render_concurrent_jobs_per_user", 1)
    monkeypatch.setattr(main.shutil, "which", lambda name: "/usr/bin/ffmpeg")
    # Keep accepted jobs queued so a second request observes the active-job ceiling.
    monkeypatch.setattr(main, "process_render_job", lambda *args: None)
    video = bytes.fromhex("000000186674797069736f6d") + b"test-video"
    headers_a = {"Authorization": "Bearer render-a"}
    headers_b = {"Authorization": "Bearer render-b"}

    with TestClient(main.app) as client:
        upload_a = client.post("/api/media", headers=headers_a, files={"file": ("a.mp4", video, "video/mp4")})
        assert upload_a.status_code == 201
        first_a = client.post(
            "/api/video/render",
            headers=headers_a,
            json={"media_id": upload_a.json()["id"], "aspect_ratio": "9:16"},
        )
        second_a = client.post(
            "/api/video/render",
            headers=headers_a,
            json={"media_id": upload_a.json()["id"], "aspect_ratio": "9:16"},
        )

        upload_b = client.post("/api/media", headers=headers_b, files={"file": ("b.mp4", video, "video/mp4")})
        assert upload_b.status_code == 201
        first_b = client.post(
            "/api/video/render",
            headers=headers_b,
            json={"media_id": upload_b.json()["id"], "aspect_ratio": "9:16"},
        )

    assert first_a.status_code == 202
    assert second_a.status_code == 429
    assert "Batas render aktif" in second_a.json()["detail"]
    assert first_b.status_code == 202
