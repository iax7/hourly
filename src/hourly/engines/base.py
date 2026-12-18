"""Common interface for speech engines.

To add a new engine: create a module in this folder with a class inheriting
from `Engine`, declare `name` and `slow`, implement `detect`, `fingerprint`
and `synth`, and register it in `ENGINES` (in `engines/__init__.py`). The CLI,
the cache and the announcer need no changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Sequence


@dataclass(frozen=True)
class Detection:
    """Result of looking for the engine on the system."""

    ok: bool
    detail: str = ""


class Engine:
    """Turns text into a WAV file.

    `slow` tells whether synthesizing is expensive enough to be worth caching
    (Piper loads a model of several hundred MB; espeak-ng takes milliseconds).
    """

    name: ClassVar[str] = ""
    label: ClassVar[str] = ""
    slow: ClassVar[bool] = True
    #: File extension of the synthesized audio ("wav" or "mp3").
    extension: ClassVar[str] = "wav"

    def detect(self) -> Detection:
        raise NotImplementedError

    def info(self) -> list[tuple[str, str]]:
        """(label, value) rows shown by --check."""
        return []

    def fingerprint(self) -> str:
        """Fingerprint of everything that changes the audio (binary, model, voice...)."""
        raise NotImplementedError

    def synth(self, text: str, dest: Path) -> bool:
        """Write the WAV for `text` to `dest`; False if it could not."""
        raise NotImplementedError

    def synth_many(self, items: Sequence[tuple[str, Path]]) -> int:
        """Synthesize several texts; one by one by default.

        Engines able to load the model once for a whole batch (Piper) should
        override this. Returns how many WAV files were written.
        """
        return sum(1 for text, dest in items if self.synth(text, dest))

    def speak_direct(self, text: str) -> bool:
        """Speak without an intermediate file, if the engine can."""
        return False
