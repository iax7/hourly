"""Chime synthesis: a small, self-contained two-note bell.

Everything that shapes the sound lives here as tuning constants. After
changing any of them, bump CHIME_VERSION so existing cached chimes are
regenerated automatically.
"""

from __future__ import annotations

import array
import math
import wave
from pathlib import Path

CHIME_VERSION = "2"

#: Sample rate of the generated WAV.
SAMPLE_RATE = 44100
#: Fade-in and fade-out times in seconds (avoid clicks at the edges).
ATTACK = 0.015
RELEASE = 0.15
#: Silence between the two notes in seconds.
GAP = 0.10
#: (frequency ratio, relative level, decay multiplier): a warm fundamental
#: with a slight slow beat plus faint, fast-decaying bell partials.
PARTIALS = (
    (1.0, 0.64, 1.0),
    (1.0015, 0.36, 1.0),
    (2.0, 0.11, 1.8),
    (2.76, 0.035, 2.6),
    (4.07, 0.012, 3.5),
)
#: (frequency Hz, duration s, amplitude, exponential decay rate).
NOTES = (
    (1046.5, 0.65, 0.27, 3.8),
    (1568.0, 0.95, 0.21, 3.2),
)


def ensure_chime(path: Path) -> bool:
    """Generate the chime if missing or outdated; True if it is ready to play."""
    key = path.with_suffix(".key")
    current = f"v{CHIME_VERSION}\n"
    try:
        if (
            path.is_file()
            and path.stat().st_size > 0
            and key.read_text() == current
        ):
            return True
    except OSError:
        pass
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_chime(path)
        key.write_text(current)
    except OSError:
        return False
    return path.is_file() and path.stat().st_size > 0


def _tone(
    freq: float, duration: float, amp: float, decay: float
) -> list[float]:
    """One soft bell note from the module-level tuning constants."""
    out = []
    for i in range(int(SAMPLE_RATE * duration)):
        t = i / SAMPLE_RATE
        envelope = math.exp(-decay * t)
        if t < ATTACK:
            envelope *= 0.5 - 0.5 * math.cos(math.pi * t / ATTACK)
        if t > duration - RELEASE:
            envelope *= 0.5 + 0.5 * math.cos(
                math.pi * (t - (duration - RELEASE)) / RELEASE
            )
        sample = 0.0
        for ratio, level, speed in PARTIALS:
            sample += (
                level
                * math.exp(-decay * (speed - 1.0) * t)
                * math.sin(2.0 * math.pi * freq * ratio * t)
            )
        out.append(amp * envelope * sample)
    return out


def _write_chime(path: Path) -> None:
    """Render the chime WAV from the module-level tuning constants."""
    buf: list[float] = []
    for index, (freq, duration, amp, decay) in enumerate(NOTES):
        if index:
            buf.extend([0.0] * int(GAP * SAMPLE_RATE))
        buf.extend(_tone(freq, duration, amp, decay))
    samples = array.array(
        "h", (max(-32767, min(32767, int(sample * 32767))) for sample in buf)
    )
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(samples.tobytes())
