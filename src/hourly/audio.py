"""Audio playback and player detection."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

PLAYERS = ("pw-play", "paplay", "aplay")


def detect_player() -> str | None:
    """First available player: PipeWire, PulseAudio or ALSA."""
    for candidate in PLAYERS:
        if shutil.which(candidate):
            return candidate
    return None


def play(player: str | None, path: Path) -> bool:
    """Play an audio file; returns False if there is no player or it fails."""
    if not player or not path.is_file():
        return False
    target = path
    converted: Path | None = None
    # aplay only understands WAV; convert MP3 with ffmpeg if available.
    if player == "aplay" and path.suffix.lower() != ".wav":
        converted = _to_wav(path)
        if converted is None:
            return False
        target = converted
    try:
        result = subprocess.run(
            [player, str(target)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        return False
    finally:
        if converted is not None:
            converted.unlink(missing_ok=True)
    return result.returncode == 0


def _to_wav(src: Path) -> Path | None:
    """Convert `src` to a temporary WAV with ffmpeg; None if not possible."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    try:
        handle, name = tempfile.mkstemp(prefix="hourly-", suffix=".wav")
    except OSError:
        return None
    os.close(handle)
    target = Path(name)
    try:
        result = subprocess.run(
            [ffmpeg, "-y", "-loglevel", "error", "-i", str(src), str(target)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        target.unlink(missing_ok=True)
        return None
    if result.returncode != 0 or target.stat().st_size == 0:
        target.unlink(missing_ok=True)
        return None
    return target
