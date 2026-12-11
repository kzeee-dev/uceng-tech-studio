from pathlib import Path

from fastapi.testclient import TestClient

from app import main
from app import video_factory


def test_render_service_builds_safe_ffmpeg_command(monkeypatch, tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    destination = tmp_path / "output.mp4"
    captured = {}

    class Result:
        returncode = 0
        stderr = ""

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        destination.write_bytes(b"rendered")
        return Result()

    monkeypatch.setattr(video_factory.shutil, "which", lambda name: "/usr/bin/ffmpeg")
    monkeypatch.setattr(video_factory.subprocess, "run", fake_run)
    video_factory.render_video_file(source, destination, "9:16", timeout_seconds=900)

    assert destination.read_bytes() == b"rendered"
    assert "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1" in captured["command"]
    assert "shell" not in captured["kwargs"]
    assert captured["kwargs"]["timeout"] == 900\n\n\ndef test_render_service_stops_ffmpeg_after_configured_timeout(monkeypatch, tmp_path):\n    source = tmp_path / "source.mp4"\n    source.write_bytes(b"source")\n    destination = tmp_path / "output.mp4"\n\n    def timeout_run(command, **kwargs):\n        assert kwargs["timeout"] == 17\n        raise video_factory.subprocess.TimeoutExpired(command, kwargs["timeout"])\n\n    monkeypatch.setattr(video_factory.shutil, "which", lambda name: "/usr/bin/ffmpeg")\n    monkeypatch.setattr(video_factory.subprocess, "run", timeout_run)\n    import pytest\n    with pytest.raises(RuntimeError, match="melewati batas waktu 17 detik"):\n        video_factory.render_video_file(source, destination, "9:16", timeout_seconds=17)


def test_render_api_creates_job_and_output(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "render.db"))
    monkeypatch.setattr(main, "MEDIA_ROOT", tmp_path / "media")
    monkeypatch.setattr(main.shutil, "which", lambda name: "/usr/bin/ffmpeg")

    def fake_render(source, destination, aspect_ratio, voiceover=None, timeout_seconds=1800):\n        assert timeout_seconds == main.settings.render_job_timeout_seconds
        assert source.is_file()
        assert aspect_ratio == "9:16"
        if voiceover is not None:
            assert voiceover.is_file()
        destination.write_bytes(b"rendered-video")

    monkeypatch.setattr(main, "render_video_file", fake_render)
    with TestClient(main.app) as client:
        uploaded = client.post("/api/media", files={"file": ("source.mp4", bytes.fromhex("000000186674797069736f6d") + b"video-bytes", "video/mp4")})
        assert uploaded.status_code == 201
        audio = client.post("/api/media", files={"file": ("voice.mp3", b"ID3" + b"audio-bytes", "audio/mpeg")})
        response = client.post("/api/video/render", json={"media_id": uploaded.json()["id"], "aspect_ratio": "9:16", "audio_media_id": audio.json()["id"]})
        assert response.status_code == 202
        job = client.get(f"/api/video/jobs/{response.json()['id']}")
        media = client.get("/api/media")

    assert job.status_code == 200
    assert job.json()["status"] == "completed"
    assert job.json()["output_media_id"] is not None
    assert len(media.json()["items"]) == 3


def test_render_api_requires_ffmpeg(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "no-ffmpeg.db"))
    monkeypatch.setattr(main, "MEDIA_ROOT", tmp_path / "media")
    monkeypatch.setattr(main.shutil, "which", lambda name: None)
    with TestClient(main.app) as client:
        response = client.post("/api/video/render", json={"media_id": 1})
    assert response.status_code == 503


def test_render_api_rejects_non_video_media(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "image.db"))
    monkeypatch.setattr(main, "MEDIA_ROOT", tmp_path / "media")
    monkeypatch.setattr(main.shutil, "which", lambda name: "/usr/bin/ffmpeg")
    with TestClient(main.app) as client:
        uploaded = client.post("/api/media", files={"file": ("cover.png", bytes.fromhex("89504e470d0a1a0a") + b"image", "image/png")})
        response = client.post("/api/video/render", json={"media_id": uploaded.json()["id"]})
    assert response.status_code == 415
