from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import main
from app.auth import AuthenticatedUser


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


def test_api_isolates_media_upload_download_and_publishing_between_accounts(tmp_path, monkeypatch):
    user_a = str(uuid4())
    user_b = str(uuid4())
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "owner.db"))
    monkeypatch.setattr(main, "MEDIA_ROOT", tmp_path / "media")

    def fake_auth(authorization):
        if authorization == "Bearer account-a":
            return AuthenticatedUser(id=user_a)
        if authorization == "Bearer account-b":
            return AuthenticatedUser(id=user_b)
        raise HTTPException(status_code=401, detail="Login diperlukan.")

    monkeypatch.setattr(main, "get_current_user", fake_auth)

    with TestClient(main.app) as client:
        uploaded = client.post(
            "/api/media",
            headers={"Authorization": "Bearer account-a"},
            files={"file": ("private-a.png", bytes.fromhex("89504e470d0a1a0a") + b"account-a-private-media", "image/png")},
        )
        assert uploaded.status_code == 201
        media_id = uploaded.json()["id"]

        account_a_media = client.get("/api/media", headers={"Authorization": "Bearer account-a"})
        account_b_media = client.get("/api/media", headers={"Authorization": "Bearer account-b"})
        assert account_a_media.status_code == 200
        assert [item["id"] for item in account_a_media.json()["items"]] == [media_id]
        assert account_b_media.status_code == 200
        assert account_b_media.json()["items"] == []

        account_a_download = client.get(
            f"/api/media/{media_id}/file",
            headers={"Authorization": "Bearer account-a"},
        )
        account_b_download = client.get(
            f"/api/media/{media_id}/file",
            headers={"Authorization": "Bearer account-b"},
        )
        assert account_a_download.status_code == 200
        assert account_a_download.content == bytes.fromhex("89504e470d0a1a0a") + b"account-a-private-media"
        assert account_b_download.status_code == 404

        publishing = client.post(
            "/api/publishing/items",
            headers={"Authorization": "Bearer account-a"},
            json={
                "title": "Private account A post",
                "platform": "youtube",
                "content_format": "youtube_short",
                "caption": "Only account A",
                "scheduled_at": "2026-12-10T18:00:00+07:00",
                "status": "draft",
            },
        )
        assert publishing.status_code == 201
        account_b_publishing = client.get(
            "/api/publishing/items",
            headers={"Authorization": "Bearer account-b"},
        )
        assert account_b_publishing.status_code == 200
        assert account_b_publishing.json()["items"] == []


def test_api_isolates_render_jobs_and_background_output_between_accounts(tmp_path, monkeypatch):
    user_a = str(uuid4())
    user_b = str(uuid4())
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "owner.db"))
    monkeypatch.setattr(main, "MEDIA_ROOT", tmp_path / "media")
    monkeypatch.setattr(main.shutil, "which", lambda name: "/usr/bin/ffmpeg")

    def fake_auth(authorization):
        if authorization == "Bearer account-a":
            return AuthenticatedUser(id=user_a)
        if authorization == "Bearer account-b":
            return AuthenticatedUser(id=user_b)
        raise HTTPException(status_code=401, detail="Login diperlukan.")

    def fake_render(source, destination, aspect_ratio, voiceover=None, timeout_seconds=1800):
        assert source.is_file()
        assert aspect_ratio == "9:16"
        destination.write_bytes(b"private-render-output")

    monkeypatch.setattr(main, "get_current_user", fake_auth)
    monkeypatch.setattr(main, "render_video_file", fake_render)

    with TestClient(main.app) as client:
        uploaded = client.post(
            "/api/media",
            headers={"Authorization": "Bearer account-a"},
            files={"file": ("source.mp4", bytes.fromhex("000000186674797069736f6d") + b"account-a-video", "video/mp4")},
        )
        assert uploaded.status_code == 201
        rendered = client.post(
            "/api/video/render",
            headers={"Authorization": "Bearer account-a"},
            json={"media_id": uploaded.json()["id"], "aspect_ratio": "9:16"},
        )
        assert rendered.status_code == 202
        job_id = rendered.json()["id"]

        account_a_job = client.get(
            f"/api/video/jobs/{job_id}",
            headers={"Authorization": "Bearer account-a"},
        )
        account_b_job = client.get(
            f"/api/video/jobs/{job_id}",
            headers={"Authorization": "Bearer account-b"},
        )
        account_b_jobs = client.get(
            "/api/video/jobs",
            headers={"Authorization": "Bearer account-b"},
        )
        account_a_media = client.get(
            "/api/media",
            headers={"Authorization": "Bearer account-a"},
        )
        account_b_media = client.get(
            "/api/media",
            headers={"Authorization": "Bearer account-b"},
        )

    assert account_a_job.status_code == 200
    assert account_a_job.json()["status"] == "completed"
    assert account_a_job.json()["output_media_id"] is not None
    assert account_b_job.status_code == 404
    assert account_b_jobs.status_code == 200
    assert account_b_jobs.json()["items"] == []
    assert len(account_a_media.json()["items"]) == 2
    assert account_b_media.json()["items"] == []
