"""Local Whisper transcription through whisper.cpp CLI (CPU or Vulkan build)."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import settings


def whisper_status() -> dict:
    binary = settings.whisper_cli or shutil.which("whisper-cli") or shutil.which("main")
    model = Path(settings.whisper_model_path).expanduser() if settings.whisper_model_path else None
    available = bool(binary and Path(binary).exists() if os.path.sep in str(binary) else binary)
    return {
        "available": available,
        "binary": str(binary) if binary else None,
        "model_configured": bool(model and model.is_file()),
        "model_path": str(model) if model and model.is_file() else None,
        "preferred_backend": settings.whisper_backend,
        "supported_backends": ["cpu", "vulkan"],
    }


def transcribe_file(source: Path, language: str = "auto", backend: str = "auto") -> dict:
    """Transcribe media after normalizing it to 16 kHz mono WAV with FFmpeg."""
    status = whisper_status()
    if not status["available"]:
        raise RuntimeError("whisper.cpp belum tersedia. Jalankan scripts/build-whisper.sh.")
    if not status["model_configured"]:
        raise RuntimeError("Model Whisper belum diunduh. Atur WHISPER_MODEL_PATH ke file model multilingual.")
    if backend not in {"auto", "cpu", "vulkan"}:
        raise ValueError("Backend harus auto, cpu, atau vulkan.")

    binary = str(status["binary"])
    model = str(status["model_path"])
    with tempfile.TemporaryDirectory(prefix="uceng-whisper-") as temp_dir:
        wav = Path(temp_dir) / "input.wav"
        prefix = Path(temp_dir) / "transcript"
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("FFmpeg tidak ditemukan; diperlukan untuk normalisasi audio.")
        convert = subprocess.run(
            [ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(source),
             "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
            capture_output=True, text=True, timeout=300,
        )
        if convert.returncode:
            raise RuntimeError("Audio/video gagal dibaca oleh FFmpeg.")
        args = [binary, "-m", model, "-f", str(wav), "-l", language,
                "-otxt", "-of", str(prefix), "-nt", "-np"]
        if backend == "cpu":
            args += ["-ng"]
        elif backend == "vulkan":
            args += ["-ng"] if not _binary_has_vulkan(binary) else []
        result = subprocess.run(args, capture_output=True, text=True, timeout=3600)
        output = prefix.with_suffix(".txt")
        if result.returncode:
            detail = (result.stderr or result.stdout or "unknown error")[-1200:]
            raise RuntimeError(f"Whisper gagal memproses media: {detail}")
        if not output.is_file():
            raise RuntimeError("Whisper selesai tetapi file transkrip tidak ditemukan.")
        transcript = output.read_text(encoding="utf-8").strip()
        if not transcript:
            raise RuntimeError("Tidak ada ucapan yang berhasil dikenali.")
        detected = "vulkan" if backend == "vulkan" and _binary_has_vulkan(binary) else "cpu"
        return {"text": transcript, "backend": detected, "language": language}


def _binary_has_vulkan(binary: str) -> bool:
    """A Vulkan-enabled whisper.cpp CLI exposes Vulkan devices in its help/runtime output."""
    try:
        probe = subprocess.run([binary, "--help"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    output = (probe.stdout + probe.stderr).lower()
    return "vulkan" in output or "ggml_vulkan" in output
