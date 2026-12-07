import shutil
import subprocess
from pathlib import Path


def render_video_file(source: Path, destination: Path, aspect_ratio: str, voiceover: Path | None = None) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg tidak ditemukan. Pasang FFmpeg lalu coba lagi.")
    if aspect_ratio == "9:16":
        width, height = 1080, 1920
    elif aspect_ratio == "16:9":
        width, height = 1920, 1080
    else:
        raise ValueError("Rasio video tidak didukung.")
    if not source.is_file():
        raise FileNotFoundError("File sumber tidak ditemukan.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if voiceover is not None and not voiceover.is_file():
        raise FileNotFoundError("File voice-over tidak ditemukan.")
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source)]
    if voiceover is not None:
        command.extend(["-i", str(voiceover), "-map", "0:v:0", "-map", "1:a:0"])
    else:
        command.extend(["-map", "0:v:0", "-map", "0:a?"])
    command.extend([
        "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", str(destination),
    ])
    result = subprocess.run(command, capture_output=True, text=True, timeout=1800, check=False)
    if result.returncode != 0 or not destination.is_file() or destination.stat().st_size == 0:
        raise RuntimeError((result.stderr or "FFmpeg gagal merender video.")[-1200:])
