from pathlib import Path

import pytest

from backend.app import whisper_service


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
