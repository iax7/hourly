"""Announcing the time: phrase, chime, audio and fallbacks."""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

from .audio import play
from .cache import AudioCache, period_for_slot
from .chime import ensure_chime
from .config import Config
from .engines.base import Engine
from .phrases import phrase_for


class Announcer:
    def __init__(
        self,
        cfg: Config,
        engine: Engine,
        fallback: Engine | None,
        player: str | None,
        cache: AudioCache | None,
        chime_file: Path,
        *,
        stream=None,
        error_stream=None,
    ) -> None:
        self.cfg = cfg
        self.engine = engine
        self.fallback = fallback
        self.player = player
        self.cache = cache
        self.chime_file = chime_file
        self.out = stream if stream is not None else sys.stdout
        self.err = error_stream if error_stream is not None else sys.stderr
        self._warned = False

    def announce(self, hour24: int, minute: int) -> None:
        phrase = phrase_for(hour24, minute, self.cfg.fmt, language=self.cfg.lang)
        print(phrase, file=self.out, flush=True)
        if self.cfg.dry_run:
            return

        if self.cfg.chime and self.player and ensure_chime(self.chime_file):
            play(self.player, self.chime_file)
            time.sleep(0.15)

        if self.cache is not None:
            try:
                hit = self.cache.lookup(hour24, minute)
                if hit is None:
                    period = period_for_slot(minute)
                    hit = self.cache.get(period, hour24, minute, phrase, self.engine)
            except OSError:
                hit = None  # cache not writable: carry on without it
            if hit is not None:
                play(self.player, hit)
                return

        self._say(phrase)

    def _warn(self, message: str) -> None:
        if not self._warned:
            self._warned = True
            print(f"hourly: {message}", file=self.err, flush=True)

    def _say(self, text: str) -> None:
        if self.player:
            tmp = self._synth_temp(text, self.engine)
            if tmp is not None:
                self._play_temp(tmp)
                return
            if self.fallback is not None and self.fallback is not self.engine:
                self._warn(f"{self.engine.name} failed to synthesize; using espeak-ng")
                tmp = self._synth_temp(text, self.fallback)
                if tmp is not None:
                    self._play_temp(tmp)
                    return
        # No player (or both engines failed): let espeak speak directly.
        for engine in (self.engine, self.fallback):
            if engine is not None and engine.speak_direct(text):
                return
        self._warn("no audio player or espeak-ng available to speak")

    def _synth_temp(self, text: str, engine: Engine) -> Path | None:
        try:
            handle, name = tempfile.mkstemp(
                prefix="hourly-", suffix=f".{engine.extension}"
            )
        except OSError:
            return None
        os.close(handle)
        path = Path(name)
        if engine.synth(text, path) and path.stat().st_size > 0:
            return path
        path.unlink(missing_ok=True)
        return None

    def _play_temp(self, path: Path) -> None:
        try:
            play(self.player, path)
        finally:
            path.unlink(missing_ok=True)
