"""espeak-ng engine: fast and always available."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .base import Detection, Engine


class EspeakEngine(Engine):
    name = "espeak"
    label = "espeak-ng"
    slow = False  # milliseconds per phrase: not worth caching

    def __init__(
        self,
        voice: str = "es-419+f3",
        rate: int = 160,
        pitch: int = 48,
        amp: int = 110,
    ) -> None:
        self.voice = voice
        self.rate = rate
        self.pitch = pitch
        self.amp = amp
        self._binary = shutil.which("espeak-ng")

    @property
    def binary(self) -> Path | None:
        return Path(self._binary) if self._binary else None

    def _args(self) -> list[str]:
        return [
            self._binary or "espeak-ng",
            "-v", self.voice,
            "-s", str(self.rate),
            "-p", str(self.pitch),
            "-a", str(self.amp),
        ]

    def detect(self) -> Detection:
        if not self._binary:
            return Detection(False, "no 'espeak-ng' in PATH")
        return Detection(True)

    def info(self) -> list[tuple[str, str]]:
        rows = []
        if self._binary:
            rows.append(("binary", self._binary))
        rows.append((
            "voice",
            f"{self.voice} (rate={self.rate} pitch={self.pitch} amp={self.amp})",
        ))
        return rows

    def fingerprint(self) -> str:
        return f"espeak|{self._binary}|{self.voice}|{self.rate}|{self.pitch}|{self.amp}"

    def synth(self, text: str, dest: Path) -> bool:
        if not self._binary:
            return False
        try:
            result = subprocess.run(
                [*self._args(), "-w", str(dest), text],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            return False
        return result.returncode == 0 and dest.is_file() and dest.stat().st_size > 0

    def speak_direct(self, text: str) -> bool:
        if not self._binary:
            return False
        try:
            result = subprocess.run(
                [*self._args(), text],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            return False
        return result.returncode == 0
