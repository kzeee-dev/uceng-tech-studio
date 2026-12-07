from pathlib import Path

import edge_tts


async def synthesize_voice(text: str, voice: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    communicator = edge_tts.Communicate(text=text, voice=voice)
    await communicator.save(str(destination))
    if not destination.is_file() or destination.stat().st_size == 0:
        raise RuntimeError("Layanan TTS tidak menghasilkan file audio.")
