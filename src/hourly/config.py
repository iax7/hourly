"""Configuration: defaults, ``~/.config/hourly/config.toml`` and HOURLY_* overrides.

Preferences are read, in increasing order of priority, from:

1. the defaults in :class:`Config`,
2. ``config.toml`` at the repository root (only when running from the
   checkout, e.g. ``./hourly`` or ``python -m hourly``),
3. ``$XDG_CONFIG_HOME/hourly/config.toml`` (``~/.config/hourly/config.toml``),
4. ``HOURLY_*`` environment variables.

``HOURLY_CONFIG=/path/file.toml`` replaces the two file layers with that file,
and ``HOURLY_CONFIG=`` (empty) disables them. The command line only carries
actions (announce, --every, --pregen, --install, --check, ...); none of the
preferences are CLI flags.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10
    import tomli as tomllib

from .phrases import DEFAULT_LANGUAGE, available_languages

DEFAULT_ENGINE = "auto"
DEFAULT_VOICE = "es-419+f3"
DEFAULT_EDGE_VOICE = "es-MX-DaliaNeural"
DEFAULT_RATE = 160
DEFAULT_PITCH = 48
DEFAULT_AMP = 110
DEFAULT_FORMAT = 12
DEFAULT_CHIME = True
DEFAULT_CACHE = "auto"

#: Intervals allowed for --every, --pregen and --install.
INTERVALS = (15, 30, 60)

#: Cache modes.
CACHE_MODES = ("auto", "on", "off")

#: Documented ranges for the espeak-ng knobs.
RATE_RANGE = (120, 220)
PITCH_RANGE = (0, 99)
AMP_RANGE = (0, 200)

#: Keys accepted in config.toml, mapped to the Config attribute they set.
FILE_KEYS = {
    "engine": "engine",
    "piper_model": "piper_model",
    "voice": "voice",
    "edge_voice": "edge_voice",
    "rate": "rate",
    "pitch": "pitch",
    "amp": "amp",
    "format": "fmt",
    "lang": "lang",
    "quiet": "quiet",
    "chime": "chime",
    "cache": "cache",
}

#: Environment variables overriding the file (and the defaults).
ENV_KEYS = {
    "HOURLY_ENGINE": "engine",
    "HOURLY_PIPER_MODEL": "piper_model",
    "HOURLY_VOICE": "voice",
    "HOURLY_EDGE_VOICE": "edge_voice",
    "HOURLY_RATE": "rate",
    "HOURLY_PITCH": "pitch",
    "HOURLY_AMP": "amp",
    "HOURLY_FORMAT": "fmt",
    "HOURLY_LANG": "lang",
    "HOURLY_QUIET": "quiet",
    "HOURLY_CHIME": "chime",
    "HOURLY_CACHE": "cache",
}

_TRUTHY = ("1", "true", "yes", "on")
_FALSY = ("0", "false", "no", "off")

#: Env var replacing the config-file layers: a TOML path, or empty to disable.
CONFIG_ENV = "HOURLY_CONFIG"


def _env(env: Mapping[str, str] | None) -> Mapping[str, str]:
    return os.environ if env is None else env


def cache_root(env: Mapping[str, str] | None = None) -> Path:
    """Root folder of the audio cache (~/.cache/hourly)."""
    env = _env(env)
    home = env.get("HOME") or str(Path.home())
    base = env.get("XDG_CACHE_HOME") or str(Path(home) / ".cache")
    return Path(base) / "hourly"


def config_dir(env: Mapping[str, str] | None = None) -> Path:
    """Folder holding the configuration (~/.config/hourly)."""
    env = _env(env)
    home = env.get("HOME") or str(Path.home())
    base = env.get("XDG_CONFIG_HOME") or str(Path(home) / ".config")
    return Path(base) / "hourly"


def config_path(env: Mapping[str, str] | None = None) -> Path:
    """Path of the TOML configuration file (~/.config/hourly/config.toml)."""
    return config_dir(env) / "config.toml"


def repo_config_path() -> Path | None:
    """``config.toml`` at the repository root, or None when installed."""
    root = Path(__file__).resolve().parents[2]
    if (
        (root / "src" / "hourly" / "config.py").is_file()
        and (root / "pyproject.toml").is_file()
    ):
        return root / "config.toml"
    return None


def _config_files(env: Mapping[str, str]) -> tuple[list[Path], bool]:
    """Paths for the file layer, and whether they are explicitly required."""
    raw = env.get(CONFIG_ENV)
    if raw is not None:
        text = raw.strip()
        if not text:
            return [], False
        return [Path(text).expanduser()], True
    files: list[Path] = []
    repo = repo_config_path()
    if repo is not None:
        files.append(repo)
    user = config_path(env)
    if all(user.resolve() != path.resolve() for path in files):
        files.append(user)
    return files, False


def loaded_config_files(env: Mapping[str, str] | None = None) -> list[Path]:
    """Existing config files read by load_config, in priority order."""
    env = _env(env)
    files, _ = _config_files(env)
    return [path for path in files if path.is_file()]


def config_summary(env: Mapping[str, str] | None = None) -> str:
    """Human-readable list of the config files in use (for --check)."""
    env = _env(env)
    files = loaded_config_files(env)
    if files:
        return ", ".join(str(path) for path in files)
    raw = env.get(CONFIG_ENV)
    if raw is not None and not raw.strip():
        return f"disabled ({CONFIG_ENV} is empty)"
    return (
        f"{config_path(env)} (missing; using built-in defaults and HOURLY_*)"
    )


@dataclass(slots=True)
class Config:
    """Effective parameters for a single run of hourly."""

    engine: str = DEFAULT_ENGINE
    piper_model: Path | None = None
    voice: str = DEFAULT_VOICE
    edge_voice: str = DEFAULT_EDGE_VOICE
    rate: int = DEFAULT_RATE
    pitch: int = DEFAULT_PITCH
    amp: int = DEFAULT_AMP
    fmt: int = DEFAULT_FORMAT
    lang: str = DEFAULT_LANGUAGE
    chime: bool = DEFAULT_CHIME
    quiet: tuple[int, int] | None = None
    cache: str = DEFAULT_CACHE
    dry_run: bool = False


def parse_interval(raw: str) -> int:
    """Validate an interval: only 15, 30 or 60 minutes."""
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"invalid interval: {raw!r} (use 15, 30 or 60)") from None
    if value not in INTERVALS:
        raise ValueError(f"invalid interval: {raw!r} (use 15, 30 or 60)")
    return value


def parse_quiet(raw: str) -> tuple[int, int]:
    """Validate a quiet-hours range, e.g. '23-7'."""
    match = re.fullmatch(r"(\d{1,2})-(\d{1,2})", raw.strip())
    if not match:
        raise ValueError(f"invalid range: {raw!r} (use H-H, e.g. 23-7)")
    start, end = int(match.group(1)), int(match.group(2))
    if not (0 <= start <= 23 and 0 <= end <= 23):
        raise ValueError(f"hours out of range in {raw!r} (0-23)")
    return start, end


def parse_clock(raw: str) -> tuple[int, int]:
    """Validate a concrete time: HH:MM."""
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", raw.strip())
    if not match:
        raise ValueError(f"invalid time: {raw!r} (use HH:MM, e.g. 15:45)")
    hour, minute = int(match.group(1)), int(match.group(2))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"time out of range: {raw!r}")
    return hour, minute


def _parse_file(data: Mapping[str, Any], path: Path) -> dict[str, Any]:
    """Turn the parsed TOML table into validated Config attributes."""
    unknown = sorted(set(data) - set(FILE_KEYS))
    if unknown:
        raise ValueError(
            f"{path}: unknown option{'s' if len(unknown) > 1 else ''}: "
            f"{', '.join(unknown)}"
        )
    values: dict[str, Any] = {}
    for key, value in data.items():
        attr = FILE_KEYS[key]
        where = f"{path}: {key}"
        if attr == "piper_model":
            if not isinstance(value, str):
                raise ValueError(f"{where} must be a string")
            text = value.strip()
            values[attr] = Path(text).expanduser() if text else None
        elif attr == "quiet":
            if not isinstance(value, str):
                raise ValueError(f"{where} must be a string like \"23-7\"")
            try:
                values[attr] = parse_quiet(value)
            except ValueError as exc:
                raise ValueError(f"{where}: {exc}") from None
        elif attr == "chime":
            if not isinstance(value, bool):
                raise ValueError(f"{where} must be true or false")
            values[attr] = value
        elif attr in ("rate", "pitch", "amp", "fmt"):
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError(f"{where} must be an integer")
            values[attr] = value
        else:
            if not isinstance(value, str):
                raise ValueError(f"{where} must be a string")
            values[attr] = value.strip()
    return values


def _parse_env(env: Mapping[str, str]) -> dict[str, Any]:
    """Turn the HOURLY_* variables into Config attributes (blank ones ignored)."""
    values: dict[str, Any] = {}
    for name, attr in ENV_KEYS.items():
        raw = env.get(name)
        if raw is None or not raw.strip():
            continue
        text = raw.strip()
        if attr == "piper_model":
            values[attr] = Path(text).expanduser()
        elif attr == "quiet":
            try:
                values[attr] = parse_quiet(text)
            except ValueError as exc:
                raise ValueError(f"{name}: {exc}") from None
        elif attr == "chime":
            lowered = text.lower()
            if lowered in _TRUTHY:
                values[attr] = True
            elif lowered in _FALSY:
                values[attr] = False
            else:
                raise ValueError(
                    f"{name} must be true or false (got {raw!r})"
                )
        elif attr in ("rate", "pitch", "amp", "fmt"):
            try:
                values[attr] = int(text)
            except ValueError:
                raise ValueError(
                    f"{name} must be an integer (got {raw!r})"
                ) from None
        else:
            values[attr] = text
    return values


def validate_config(cfg: Config) -> None:
    """Reject values that make no sense, wherever they came from."""
    from .engines import engine_names  # local import: engines imports config

    engines = engine_names()
    if cfg.engine not in engines:
        raise ValueError(
            f"unknown engine: {cfg.engine!r} ({', '.join(engines)})"
        )
    if cfg.fmt not in (12, 24):
        raise ValueError(f"invalid format: {cfg.fmt!r} (use 12 or 24)")
    languages = available_languages()
    if cfg.lang not in languages:
        raise ValueError(
            f"unknown language: {cfg.lang!r} ({', '.join(languages)})"
        )
    if cfg.cache not in CACHE_MODES:
        raise ValueError(
            f"invalid cache mode: {cfg.cache!r} ({', '.join(CACHE_MODES)})"
        )
    if not cfg.edge_voice:
        raise ValueError("edge_voice cannot be empty")
    for attr, label, (low, high) in (
        ("rate", "rate", RATE_RANGE),
        ("pitch", "pitch", PITCH_RANGE),
        ("amp", "amp", AMP_RANGE),
    ):
        value = getattr(cfg, attr)
        if not low <= value <= high:
            raise ValueError(
                f"{label} out of range: {value} (use {low}-{high})"
            )


def _read_toml(path: Path) -> dict[str, Any]:
    """Read one TOML config file and validate its keys and types."""
    if not path.is_file():
        raise ValueError(f"{path} is not a file")
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc}") from None
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"{path}: invalid TOML: {exc}") from None
    return _parse_file(data, path)


def load_config(env: Mapping[str, str] | None = None) -> Config:
    """Build the effective Config from defaults, config files and HOURLY_*."""
    env = _env(env)
    values: dict[str, Any] = {}
    files, required = _config_files(env)
    for path in files:
        if not path.exists():
            if required:
                raise ValueError(f"{CONFIG_ENV}: file not found: {path}")
            continue
        values.update(_read_toml(path))
    values.update(_parse_env(env))
    cfg = Config(**values)
    validate_config(cfg)
    return cfg
