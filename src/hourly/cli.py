"""Command-line interface for hourly."""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .announce import Announcer
from .audio import detect_player
from .cache import (
    cache_enabled,
    cache_summary,
    default_log,
    make_cache,
)
from .chime import ensure_chime
from .config import (
    INTERVALS,
    Config,
    cache_root,
    config_summary,
    load_config,
    parse_clock,
    parse_interval,
)
from .engines import resolve
from .phrases import phrase_for
from .scheduler import in_quiet_hours, install_timer, run_every, uninstall_timer

EPILOG = """\
Preferences are not flags: set them in ~/.config/hourly/config.toml
(or $XDG_CONFIG_HOME/hourly/config.toml), which override the repository
config.toml used when running from the checkout. For example:

  engine = "auto"              # auto | piper | espeak | edge
  # piper_model = "/path/to/voice.onnx"
  voice = "es-419+f3"          # espeak-ng voice
  edge_voice = "es-MX-DaliaNeural"
  rate = 160                   # espeak-ng words per minute (120-220)
  pitch = 48                   # espeak-ng pitch (0-99)
  amp = 110                    # espeak-ng volume (0-200)
  format = 12                  # 12 or 24
  lang = "es"                  # es | en
  # quiet = "23-7"             # do not announce between these hours
  chime = true
  cache = "auto"               # auto | on | off

HOURLY_* environment variables override the files (e.g. HOURLY_ENGINE=edge
HOURLY_FORMAT=24 hourly --check). HOURLY_CONFIG=/path/file.toml replaces the
files; HOURLY_CONFIG= disables them. --check shows which files are in use.

Examples:
  hourly 15:45
  hourly --pregen 60
  hourly --every 60
  hourly --install 60
  hourly --check
"""

TEST_TIMES: tuple[tuple[int, int], ...] = (
    (0, 0), (1, 5), (6, 15), (7, 30), (9, 30), (12, 0),
    (12, 45), (15, 20), (18, 55), (20, 30), (23, 45),
)

_INTERVAL_HELP = "/".join(map(str, sorted(INTERVALS)))


def _arg_type(parser_fn):
    """Adapt a validator from config.py to argparse errors."""

    def convert(raw: str):
        try:
            return parser_fn(raw)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(str(exc)) from None

    convert.__name__ = parser_fn.__name__.removeprefix("parse_")
    return convert


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hourly",
        description=(
            "Announce the time out loud, macOS \u201cAnnounce the Time\u201d style. "
            "Uses Piper if installed with a Spanish voice; otherwise falls back "
            "to espeak-ng."
        ),
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "time", nargs="?", metavar="HH:MM", type=_arg_type(parse_clock),
        help="announce a concrete time (for testing)",
    )
    parser.add_argument(
        "--every", type=_arg_type(parse_interval), default=None,
        metavar="{15,30,60}",
        help="repeat every N minutes (15, 30 or 60) in the foreground",
    )
    parser.add_argument(
        "--pregen", nargs="?", const=60, type=_arg_type(parse_interval), default=None,
        metavar="{15,30,60}",
        help=f"pre-generate the day's clips every N minutes "
             f"({_INTERVAL_HELP}; default 60)",
    )
    parser.add_argument(
        "--install", type=_arg_type(parse_interval), default=None,
        metavar="{15,30,60}",
        help="pre-generate clips and install a systemd timer every N minutes (15, 30 or 60)",
    )
    parser.add_argument(
        "--uninstall", action="store_true",
        help="remove the systemd timer and delete the audio cache",
    )
    parser.add_argument(
        "--check", action="store_true",
        help="show which engine, voice, player, config and cache would be used",
    )
    parser.add_argument(
        "--test", action="store_true",
        help="print sample phrases and exit",
    )
    parser.add_argument(
        "-n", "--dry-run", action="store_true",
        help="print the phrase without speaking",
    )
    parser.add_argument(
        "-V", "--version", action="version", version=f"hourly {__version__}",
    )
    return parser


def _show_check(cfg: Config, resolved, player: str | None, root: Path) -> None:
    engine = resolved.engine
    rows = [
        ("player", player or "none"),
        ("config", config_summary()),
        ("engine", engine.label or engine.name),
        *engine.info(),
    ]
    if resolved.reason:
        rows.append(("reason", resolved.reason))
    rows.append(("format", f"{cfg.fmt}h"))
    rows.append(("chime", "on" if cfg.chime else "off"))
    rows.append(("language", cfg.lang))
    rows.append(("cache", cache_summary(cfg, engine, root)))
    for label, value in rows:
        print(f"{label:<11} : {value}")


def _run_pregen(cfg: Config, engine, interval: int, root: Path):
    if cfg.chime:
        ensure_chime(root / "chime.wav")
    cache = make_cache(cfg, engine, root)
    ready, total = cache.pregen(
        interval,
        lambda hour, minute: phrase_for(hour, minute, cfg.fmt, language=cfg.lang),
        engine,
        log=default_log,
    )
    directory = cache.dir_for(interval)
    if ready < total:
        print(
            f"Incomplete cache: {ready}/{total} clips in {directory}",
            file=sys.stderr,
            flush=True,
        )
        return None
    print(f"Cache ready: {ready}/{total} clips in {directory}", flush=True)
    return directory


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        cfg = load_config()
    except ValueError as exc:
        print(f"hourly: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        cfg.dry_run = True

    root = cache_root()

    if args.uninstall:
        return uninstall_timer(root)

    if args.test:
        for hour, minute in TEST_TIMES:
            label = f"{hour}:{minute:02d}"
            print(f"{label:<6} {phrase_for(hour, minute, cfg.fmt, language=cfg.lang)}")
        return 0

    resolved = resolve(cfg)
    engine = resolved.engine

    if args.check:
        _show_check(cfg, resolved, detect_player(), root)
        return 0

    if not resolved.ok:
        print(f"hourly: no speech engine available: {resolved.reason}", file=sys.stderr)
        return 1

    if resolved.warning:
        print(f"hourly: {resolved.warning}", file=sys.stderr)

    if args.install is not None:
        _run_pregen(cfg, engine, args.install, root)
        executable = Path(sys.argv[0]).resolve()
        return install_timer(args.install, executable)

    if args.pregen is not None:
        return 0 if _run_pregen(cfg, engine, args.pregen, root) else 1

    cache = make_cache(cfg, engine, root) if cache_enabled(cfg, engine) else None
    announcer = Announcer(
        cfg,
        engine,
        resolved.fallback,
        detect_player(),
        cache,
        root / "chime.wav",
        extra_fallbacks=resolved.extra_fallbacks,
    )

    if args.time is not None:
        announcer.announce(*args.time)
        return 0

    if args.every is not None:
        if cache is not None:
            _run_pregen(cfg, engine, args.every, root)
        try:
            run_every(args.every, announcer.announce, cfg.quiet)
        except KeyboardInterrupt:
            return 0
        return 0

    now = dt.datetime.now()
    if in_quiet_hours(cfg.quiet, now.hour):
        return 0
    announcer.announce(now.hour, now.minute)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
