"""Audio cache: ~/.cache/hourly/<interval>/HHMM.<ext>.

Each interval folder (`60`, `30`, `15` or `on-demand` for one-off times)
stores in `.key` a fingerprint of engine, model, parameters, format and source
code. If the fingerprint does not match, its audio files are deleted and
regenerated. The extension is `.wav` for local engines and `.mp3` for online
ones.

The cache turns itself on for slow engines (Piper) and off for fast ones
(espeak-ng), although it can be forced with cache = "on"|"off" in config.toml.
"""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from .config import Config
from .engines.base import Engine

#: Cache intervals, from most specific to most general.
PERIODS = ("60", "30", "15", "on-demand")

PhraseFn = Callable[[int, int], str]
LogFn = Callable[[str], None]


def source_hash() -> str:
    """Fingerprint of hourly's code and strings: when they change, the cache
    invalidates itself."""
    root = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    paths = sorted(p for p in root.rglob("*") if p.suffix in (".py", ".toml"))
    for path in paths:
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def cache_enabled(cfg: Config, engine: Engine) -> bool:
    """Cache policy: automatic, based on engine speed."""
    if cfg.cache == "on":
        return True
    if cfg.cache == "off":
        return False
    return engine.slow


def cache_summary(cfg: Config, engine: Engine, root: Path) -> str:
    """Human-readable cache status line for --check."""
    if cache_enabled(cfg, engine):
        why = 'cache = "on"' if cfg.cache == "on" else f"automatic: {engine.name} is slow"
        return f"enabled ({why}) in {root}"
    why = 'cache = "off"' if cfg.cache == "off" else f"{engine.name} is fast"
    return f"disabled ({why})"


def period_for_slot(minute: int) -> str:
    """Interval folder a given minute of the clock belongs to."""
    if minute == 0:
        return "60"
    if minute == 30:
        return "30"
    if minute % 15 == 0:
        return "15"
    return "on-demand"


def make_cache(cfg: Config, engine: Engine, root: Path) -> "AudioCache":
    fingerprint = f"{engine.fingerprint()}|fmt={cfg.fmt}|lang={cfg.lang}|src={source_hash()}"
    return AudioCache(root, fingerprint)


class AudioCache:
    def __init__(self, root: Path, fingerprint: str) -> None:
        self.root = root
        self.fingerprint = fingerprint

    def dir_for(self, period: int | str) -> Path:
        return self.root / str(period)

    def _prepare(self, period: str) -> Path:
        directory = self.dir_for(period)
        directory.mkdir(parents=True, exist_ok=True)
        key_file = directory / ".key"
        try:
            current = key_file.read_text().strip()
        except OSError:
            current = None
        if current is not None and current != self.fingerprint:
            for pattern in ("*.wav", "*.mp3"):
                for stale in directory.glob(pattern):
                    stale.unlink(missing_ok=True)
        if current != self.fingerprint:
            key_file.write_text(self.fingerprint + "\n")
        return directory

    def lookup(self, hour24: int, minute: int) -> Path | None:
        """Look for the clip of a time in any current interval folder."""
        stem = f"{hour24:02d}{minute:02d}"
        for period in PERIODS:
            directory = self.dir_for(period)
            try:
                if (directory / ".key").read_text().strip() != self.fingerprint:
                    continue
            except OSError:
                continue
            for suffix in ("wav", "mp3"):
                path = directory / f"{stem}.{suffix}"
                if path.is_file() and path.stat().st_size > 0:
                    return path
        return None

    def get(
        self,
        period: str,
        hour24: int,
        minute: int,
        text: str,
        engine: Engine,
    ) -> Path | None:
        """Return the clip for a time, generating it into the cache if missing."""
        directory = self._prepare(period)
        suffix = engine.extension
        dest = directory / f"{hour24:02d}{minute:02d}.{suffix}"
        if dest.is_file() and dest.stat().st_size > 0:
            return dest

        fd, name = tempfile.mkstemp(dir=directory, prefix=".tmp-", suffix=f".{suffix}")
        os.close(fd)
        tmp = Path(name)
        try:
            if engine.synth(text, tmp) and tmp.stat().st_size > 0:
                os.replace(tmp, dest)
                return dest
        finally:
            tmp.unlink(missing_ok=True)
        return None

    def pregen(
        self,
        interval: int,
        phrase: PhraseFn,
        engine: Engine,
        log: LogFn | None = None,
    ) -> tuple[int, int]:
        """Generate the day's clips every `interval` minutes.

        Returns (ready, total). With Piper the whole batch is synthesized in
        one call if the binary supports --output-dir (loads the model once).
        """
        directory = self._prepare(str(interval))
        extension = engine.extension
        missing: list[tuple[str, Path]] = []
        for hour in range(24):
            for minute in range(0, 60, interval):
                dest = directory / f"{hour:02d}{minute:02d}.{extension}"
                if dest.is_file() and dest.stat().st_size > 0:
                    continue
                missing.append((phrase(hour, minute), dest))

        if missing and log:
            log(f"Generating {len(missing)} clips with {engine.name}…")
        if missing:
            engine.synth_many(missing)

        total = 24 * 60 // interval
        ready = 0
        for hour in range(24):
            for minute in range(0, 60, interval):
                dest = directory / f"{hour:02d}{minute:02d}.{extension}"
                if dest.is_file() and dest.stat().st_size > 0:
                    ready += 1
        return ready, total


def default_log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)
