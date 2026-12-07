from __future__ import annotations

import asyncio
import subprocess
import tempfile
from pathlib import Path

import edge_tts


async def _synth_mp3(text: str, voice: str, mp3_path: Path, rate: str = "+0%", pitch: str = "+0Hz") -> None:
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    await communicate.save(str(mp3_path))


def synthesize_ogg(
    text: str,
    out_path: Path,
    voice: str = "hi-IN-MadhurNeural",
    rate: str = "+0%",
    pitch: str = "+0Hz",
    noise_amp: float = 0.0,
    phone_band: bool = False,
    bitrate: str = "24k",
) -> Path:
    """Generate a WhatsApp-style Opus .ogg voice note via edge-tts + ffmpeg, with optional acoustic perturbations."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        mp3_path = Path(tmpdir) / "speech.mp3"
        asyncio.run(_synth_mp3(text, voice, mp3_path, rate=rate, pitch=pitch))

        cmd: list[str] = ["ffmpeg", "-y", "-i", str(mp3_path)]
        filters: list[str] = []
        if phone_band:
            filters.append("highpass=f=300,lowpass=f=3400,aresample=8000,aresample=16000")

        if noise_amp > 0:
            # Mix subtle broadband mandi background noise before Opus compression
            base_filter = ",".join(filters) if filters else "anull"
            fc = (
                f"[0:a]{base_filter}[sig];"
                f"anoisesrc=color=pink:amplitude={noise_amp}:sample_rate=16000[nz];"
                f"[sig][nz]amix=inputs=2:duration=shortest:normalize=0[out]"
            )
            cmd.extend(["-filter_complex", fc, "-map", "[out]"])
        elif filters:
            cmd.extend(["-af", ",".join(filters)])

        cmd.extend(["-c:a", "libopus", "-b:a", bitrate, "-vbr", "on", str(out_path)])
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_path
