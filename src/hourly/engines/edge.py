"""Edge TTS engine: free Microsoft Read Aloud voices over the network.

Uses the `edge-tts` Python package if importable, or the `edge-tts` command
line tool if it is on PATH. Output is MP3, so the audio cache stores `.mp3`
files; the network is only needed while generating them, playback stays
offline.
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path
from typing import Sequence

from ..config import DEFAULT_EDGE_VOICE
from .base import Detection, Engine

#: Parallel requests used when synthesizing a batch.
CONCURRENCY = 4


class EdgeEngine(Engine):
    name = "edge"
    label = "edge (Microsoft Read Aloud)"
    slow = True  # network round-trip per clip: always cache
    extension = "mp3"

    def __init__(self, voice: str = DEFAULT_EDGE_VOICE) -> None:
        self.voice = voice
        self._module = None
        self._cli: str | None = None
        self._detected: Detection | None = None

    @property
    def backend(self) -> str:
        self.detect()
        if self._module is not None:
            return "python module"
        if self._cli:
            return f"cli: {self._cli}"
        return "not installed"

    def detect(self) -> Detection:
        if self._detected is None:
            try:
                import edge_tts
            except ImportError:
                self._module = None
            else:
                self._module = edge_tts
            self._cli = shutil.which("edge-tts")
            if self._module is not None:
                self._detected = Detection(True, "python module")
            elif self._cli:
                self._detected = Detection(True, f"cli: {self._cli}")
            else:
                self._detected = Detection(
                    False,
                    "edge-tts is not installed (pip install edge-tts)",
                )
        return self._detected

    def info(self) -> list[tuple[str, str]]:
        return [("backend", self.backend), ("voice", self.voice)]

    def fingerprint(self) -> str:
        self.detect()
        if self._module is not None:
            backend = "python"
        elif self._cli:
            backend = f"cli:{self._cli}"
        else:
            backend = "none"
        return f"edge|{backend}|{self.voice}"

    async def _save_all(self, items: Sequence[tuple[str, Path]]) -> int:
        semaphore = asyncio.Semaphore(CONCURRENCY)

        async def one(text: str, dest: Path) -> bool:
            async with semaphore:
                try:
                    communicate = self._module.Communicate(text, self.voice)
                    audio = bytearray()
                    async for chunk in communicate.stream():
                        if chunk.get("type") == "audio" and chunk.get("data"):
                            audio.extend(chunk["data"])
                    if audio:
                        dest.write_bytes(bytes(audio))
                        return True
                except Exception:
                    return False
                return False

        outcomes = await asyncio.gather(
            *(one(text, dest) for text, dest in items)
        )
        return sum(1 for ok in outcomes if ok)

    def _synth_cli(self, text: str, dest: Path) -> bool:
        if not self._cli:
            return False
        try:
            result = subprocess.run(
                [
                    self._cli,
                    "--voice", self.voice,
                    "--text", text,
                    "--write-media", str(dest),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0 and dest.is_file() and dest.stat().st_size > 0

    def synth_many(self, items: Sequence[tuple[str, Path]]) -> int:
        if not items or not self.detect().ok:
            return 0
        if self._module is not None:
            try:
                return asyncio.run(self._save_all(items))
            except Exception:
                return sum(
                    1
                    for _, dest in items
                    if dest.is_file() and dest.stat().st_size > 0
                )
        return sum(1 for text, dest in items if self._synth_cli(text, dest))

    def synth(self, text: str, dest: Path) -> bool:
        if not self.detect().ok:
            return False
        if self._module is not None:
            try:
                return asyncio.run(self._save_all([(text, dest)])) == 1
            except Exception:
                if dest.is_file() and dest.stat().st_size > 0:
                    return True
        return self._synth_cli(text, dest)
