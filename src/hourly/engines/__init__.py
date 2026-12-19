"""Engine registry and selection of the effective engine."""

from __future__ import annotations

from dataclasses import dataclass

from ..config import Config
from .base import Detection, Engine
from .edge import EdgeEngine
from .espeak import EspeakEngine
from .piper import PiperEngine

#: Every available engine, by name. Adding one here is all it takes for it to
#: show up in --check and to be accepted as `engine` in config.toml.
ENGINES: dict[str, type[Engine]] = {
    engine.name: engine for engine in (PiperEngine, EspeakEngine, EdgeEngine)
}

AUTO = "auto"

_DISPLAY = {
    "piper": "Piper",
    "espeak": "espeak-ng",
    "edge": "Edge TTS",
}


def engine_names() -> list[str]:
    return [AUTO, *ENGINES]


def build(name: str, cfg: Config) -> Engine:
    if name == "piper":
        return PiperEngine(cfg.piper_model)
    if name == "espeak":
        return EspeakEngine(cfg.voice, cfg.rate, cfg.pitch, cfg.amp)
    if name == "edge":
        return EdgeEngine(cfg.edge_voice)
    raise ValueError(f"unknown engine: {name}")


@dataclass(frozen=True)
class Resolved:
    """Chosen engine, with its reason and fallbacks if speech fails."""

    engine: Engine
    ok: bool
    reason: str = ""
    fallback: Engine | None = None
    warning: str = ""
    extra_fallbacks: tuple[Engine, ...] = ()

    @property
    def fallbacks(self) -> tuple[Engine, ...]:
        chain = (self.fallback,) if self.fallback is not None else ()
        return chain + self.extra_fallbacks


def resolve(cfg: Config) -> Resolved:
    """Pick the engine: in 'auto', Piper if available, otherwise espeak-ng."""
    espeak = build("espeak", cfg)
    if cfg.engine == "espeak":
        detection = espeak.detect()
        return Resolved(espeak, detection.ok, reason=detection.detail)

    if cfg.engine == "auto":
        piper = build("piper", cfg)
        piper_detection = piper.detect()
        if piper_detection.ok:
            return Resolved(piper, True, fallback=espeak)
        espeak_detection = espeak.detect()
        return Resolved(
            espeak,
            espeak_detection.ok,
            reason=f"Piper unavailable ({piper_detection.detail})",
        )

    engine = build(cfg.engine, cfg)
    detection = engine.detect()
    if detection.ok:
        piper = build("piper", cfg)
        if piper.detect().ok:
            return Resolved(engine, True, fallback=piper, extra_fallbacks=(espeak,))
        return Resolved(engine, True, fallback=espeak)

    espeak_detection = espeak.detect()
    display = _DISPLAY.get(cfg.engine, cfg.engine)
    return Resolved(
        espeak,
        espeak_detection.ok,
        reason=f"{display} unavailable: {detection.detail}",
        warning=f"cannot use {display}: {detection.detail}; using espeak-ng",
    )


__all__ = [
    "AUTO",
    "ENGINES",
    "Detection",
    "Engine",
    "Resolved",
    "build",
    "engine_names",
    "resolve",
]
