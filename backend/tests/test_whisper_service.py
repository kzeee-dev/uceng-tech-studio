import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import main
from app.auth import AuthenticatedUser

from app import whisper_service


def test_explicit_vulkan_requires_vulkan_build(monkeypatch, tmp_path):
    monkeypatch.setattr(whisper_service, "whisper_status", lambda: {
        "available": True,
        "binary": "/fake/whisper-cli",
        "model_configured": True,
        "model_path": "/fake/model.bin",
        "compiled_backend": "cpu",
    })
    with pytest.raises(RuntimeError, match="belum dibangun dengan Vulkan"):
        whisper_service.transcribe_file(tmp_path / "audio.wav", backend="vulkan")


def test_missing_whisper_binary_is_reported(monkeypatch, tmp_path):
    monkeypatch.setattr(whisper_service, "whisper_status", lambda: {
        "available": False,
        "binary": None,
        "model_configured": False,
        "model_path": None,
        "compiled_backend": "cpu",
    })
    with pytest.raises(RuntimeError, match="belum tersedia"):
        whisper_service.transcribe_file(tmp_path / "audio.wav")



def test_whisper_upload_validates_signature_and_streams_file(monkeypatch, tmp_path):
    monkeypatch.setattr(
        main,
        "get_current_user",
        lambda authorization: AuthenticatedUser(id="9f8d5e35-5e4d-4cc2-96f8-8efed0a0b80b"),
    )
    observed = {}

    def fake_transcribe(path, language="auto", backend="auto"):
        observed["content"] = path.read_bytes()
        observed["language"] = language
        return {"text": "transcribed"}

    monkeypatch.setattr(main, "transcribe_file", fake_transcribe)
    audio = b"RIFF0000WAVE" + b"sample-audio-data"

    with TestClient(main.app) as client:
        valid = client.post(
            "/api/whisper/transcribe",
            files={"file": ("voice.wav", audio, "audio/wav")},
            params={"language": "id"},
            headers={"Authorization": "Bearer whisper-test"},
        )
        invalid = client.post(
            "/api/whisper/transcribe",
            files={"file": ("spoofed.wav", b"not audio", "audio/wav")},
            headers={"Authorization": "Bearer whisper-test"},
        )

    assert valid.status_code == 200
    assert valid.json() == {"text": "transcribed"}
    assert observed["content"] == audio
    assert observed["language"] == "id"
    assert invalid.status_code == 415
