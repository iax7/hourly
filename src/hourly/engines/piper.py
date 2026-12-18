"""Piper engine: neural voice, slow to load but cacheable."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Sequence

from .base import Detection, Engine


def _voice_dirs() -> list[Path]:
    """Folders where .onnx models usually live."""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    home = Path.home()
    return [
        data / "piper-voices",
        data / "piper" / "voices",
        data / "piper",
        home / ".local" / "share" / "piper-voices",
        home / ".local" / "share" / "piper" / "voices",
        home / ".local" / "share" / "piper",
        Path("/usr/share/piper-voices"),
        Path("/usr/local/share/piper-voices"),
        Path("/usr/share/piper"),
    ]


@lru_cache(maxsize=4)
def _help_text(binary: str) -> str:
    try:
        result = subprocess.run(
            [binary, "--help"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (result.stdout or "") + (result.stderr or "")


def _walk_onnx(root: Path, max_depth: int = 6):
    base_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root):
        depth = len(Path(dirpath).parts) - base_depth
        if depth >= max_depth:
            dirnames[:] = []
        for filename in filenames:
            if filename.endswith(".onnx"):
                yield Path(dirpath) / filename


def pick_model() -> Path | None:
    """The best Spanish .onnx model found in the usual folders."""
    best: Path | None = None
    best_score = -1
    seen: set[Path] = set()
    for directory in _voice_dirs():
        try:
            if not directory.is_dir():
                continue
            for path in _walk_onnx(directory):
                resolved = path.resolve()
                if resolved in seen or not resolved.is_file():
                    continue
                seen.add(resolved)
                name = resolved.name.lower()
                if "es_mx" in name or "es-419" in name or "es_419" in name:
                    score = 300
                elif "es_es" in name or "es_" in name or "spanish" in name:
                    score = 200
                else:
                    continue
                if "high" in name:
                    score += 30
                if "medium" in name:
                    score += 20
                if score > best_score:
                    best_score, best = score, resolved
        except OSError:
            continue
    return best


def _place(src: Path, dest: Path) -> bool:
    """Copy `src` to `dest` atomically (tmp file in the same folder)."""
    tmp = dest.with_name(f".{dest.name}.{os.getpid()}.tmp")
    try:
        shutil.copyfile(src, tmp)
        os.replace(tmp, dest)
        return True
    except OSError:
        return False
    finally:
        tmp.unlink(missing_ok=True)


class PiperEngine(Engine):
    name = "piper"
    label = "piper"
    slow = True  # loads a ~60 MB ONNX model on every start

    def __init__(self, model: Path | str | None = None) -> None:
        self._requested_model = Path(model) if model else None
        self._binary = shutil.which("piper-tts") or shutil.which("piper")
        self._model: Path | None = None
        self._batch = False
        self._detected: Detection | None = None

    @property
    def binary(self) -> Path | None:
        return Path(self._binary) if self._binary else None

    @property
    def model(self) -> Path | None:
        self.detect()
        return self._model

    def detect(self) -> Detection:
        if self._detected is None:
            self._detected = self._do_detect()
        return self._detected

    def info(self) -> list[tuple[str, str]]:
        rows = []
        if self._binary:
            rows.append(("binary", self._binary))
        rows.append(("model", str(self.model)))
        return rows

    def _do_detect(self) -> Detection:
        if not self._binary:
            return Detection(False, "no 'piper-tts' or 'piper' in PATH")

        help_text = _help_text(self._binary)
        if not re.search(r"--model|--output[-_]file", help_text):
            return Detection(
                False,
                f"binary '{Path(self._binary).name}' in PATH does not look like Piper TTS",
            )
        self._batch = bool(re.search(r"--output[-_]dir", help_text))

        if self._requested_model is not None:
            if not self._requested_model.is_file():
                return Detection(False, f"model does not exist: {self._requested_model}")
            self._model = self._requested_model.resolve()
            return Detection(True, str(self._model))

        self._model = pick_model()
        if self._model is None:
            return Detection(
                False,
                "piper is installed, but no Spanish voices were found in the usual folders",
            )
        return Detection(True, str(self._model))

    def fingerprint(self) -> str:
        self.detect()
        if self._model is None:
            return f"piper|{self._binary}|no-model"
        try:
            stat = self._model.stat()
            stamp = f"{stat.st_mtime_ns}:{stat.st_size}"
        except OSError:
            stamp = "?"
        return f"piper|{self._binary}|{self._model}|{stamp}"

    def _base_args(self) -> list[str]:
        self.detect()
        return [self._binary or "piper", "-m", str(self._model)]

    def synth(self, text: str, dest: Path) -> bool:
        if not self.detect().ok:
            return False
        payload = text.encode()
        # Prefer the WAV on stdout: leaves no temporary files behind.
        for args in (
            [*self._base_args(), "-f", "-"],
            [*self._base_args(), "--output_file", "-"],
        ):
            try:
                result = subprocess.run(
                    args,
                    input=payload,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    timeout=120,
                )
            except (OSError, subprocess.TimeoutExpired):
                continue
            if result.returncode == 0 and result.stdout:
                try:
                    dest.write_bytes(result.stdout)
                except OSError:
                    return False
                return dest.is_file() and dest.stat().st_size > 0

        # Last resort: let Piper write the file itself.
        try:
            result = subprocess.run(
                [*self._base_args(), "--output_file", str(dest)],
                input=payload,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0 and dest.is_file() and dest.stat().st_size > 0

    def synth_many(self, items: Sequence[tuple[str, Path]]) -> int:
        """Load the model once for the whole batch (--output-dir)."""
        if not items:
            return 0
        if not self._batch or not self.detect().ok:
            return super().synth_many(items)

        payload = "\n".join(text for text, _ in items) + "\n"
        written = 0
        with tempfile.TemporaryDirectory(prefix="hourly-piper-") as tmpdir:
            try:
                result = subprocess.run(
                    [
                        *self._base_args(),
                        "-d", tmpdir,
                        "--output-dir-naming", "text",
                    ],
                    input=payload.encode(),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=600,
                )
            except (OSError, subprocess.TimeoutExpired):
                return super().synth_many(items)
            if result.returncode != 0:
                return super().synth_many(items)

            for text, dest in items:
                src = Path(tmpdir) / f"{text}.wav"
                if src.is_file() and src.stat().st_size > 0 and _place(src, dest):
                    written += 1
                elif self.synth(text, dest):
                    written += 1
        return written
