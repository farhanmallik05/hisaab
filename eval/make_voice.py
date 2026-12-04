from __future__ import annotations

import asyncio
import subprocess
import tempfile
from pathlib import Path

import edge_tts


async def _synth_mp3(text: str, voice: str, mp3_path: Path) -> None:
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(str(mp3_path))


def synthesize_ogg(text: str, out_path: Path, voice: str = "hi-IN-MadhurNeural") -> Path:
    """Generate a WhatsApp-style Opus .ogg voice note via edge-tts + ffmpeg."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        mp3_path = Path(tmpdir) / "speech.mp3"
        asyncio.run(_synth_mp3(text, voice, mp3_path))
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(mp3_path),
                "-c:a",
                "libopus",
                "-b:a",
                "24k",
                "-vbr",
                "on",
                str(out_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    return out_path
