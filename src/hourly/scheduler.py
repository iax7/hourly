"""Periodic announcing: the --every loop and the systemd timer."""

from __future__ import annotations

import datetime as dt
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from .config import INTERVALS

Quiet = tuple[int, int] | None
TickFn = Callable[[int, int], None]


def in_quiet_hours(quiet: Quiet, hour: int) -> bool:
    """True if `hour` falls inside the quiet range (may wrap past midnight)."""
    if not quiet:
        return False
    start, end = quiet
    if start <= end:
        return start <= hour < end
    return hour >= start or hour < end


def next_boundary(now: dt.datetime, interval: int) -> dt.datetime:
    """Next minute that is a multiple of `interval` on the wall clock."""
    if interval not in INTERVALS:
        raise ValueError(f"invalid interval: {interval} (use 15, 30 or 60)")
    base = now.replace(second=0, microsecond=0)
    minute = (base.minute // interval + 1) * interval
    if minute >= 60:
        return base.replace(minute=0) + dt.timedelta(hours=1)
    return base.replace(minute=minute)


def run_every(
    interval: int,
    tick: TickFn,
    quiet: Quiet = None,
    *,
    now_fn: Callable[[], dt.datetime] = dt.datetime.now,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> None:
    """Call `tick(hour, minute)` on every multiple of `interval` minutes."""
    while True:
        now = now_fn()
        boundary = next_boundary(now, interval)
        delay = (boundary - now).total_seconds()
        if delay > 0:
            sleep_fn(delay)
        if in_quiet_hours(quiet, boundary.hour):
            continue
        tick(boundary.hour, boundary.minute)


def _systemd_quote(path: Path) -> str:
    text = str(path)
    if any(char.isspace() for char in text) or '"' in text or "\\" in text:
        escaped = text.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return text


def install_timer(
    interval: int,
    executable: Path,
    *,
    unit_dir: Path | None = None,
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> int:
    """Create and enable hourly.service + hourly.timer every `interval` minutes."""
    if interval not in INTERVALS:
        raise ValueError(f"invalid interval: {interval} (use 15, 30 or 60)")
    unit_dir = unit_dir or (Path.home() / ".config" / "systemd" / "user")
    # systemd minutes run from 0 to 59: 60 means "*:00:00".
    calendar = "*-*-* *:00:00" if interval == 60 else f"*-*-* *:0/{interval}:00"

    unit_dir.mkdir(parents=True, exist_ok=True)
    (unit_dir / "hourly.service").write_text(
        "[Unit]\n"
        "Description=Announce the time out loud\n"
        "\n"
        "[Service]\n"
        "Type=oneshot\n"
        f"ExecStart={_systemd_quote(executable)}\n"
    )
    (unit_dir / "hourly.timer").write_text(
        "[Unit]\n"
        f"Description=Announce the time every {interval} minutes\n"
        "\n"
        "[Timer]\n"
        f"OnCalendar={calendar}\n"
        "Persistent=false\n"
        "\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )
    run(["systemctl", "--user", "daemon-reload"], check=False)
    result = run(
        ["systemctl", "--user", "enable", "--now", "hourly.timer"],
        check=False,
    )
    if result.returncode != 0:
        print(
            "Could not enable hourly.timer; check: systemctl --user status hourly.timer",
            file=sys.stderr,
        )
        return 1
    print(
        f"Timer installed: announcing every {interval} min. "
        "Status: systemctl --user list-timers hourly.timer",
        flush=True,
    )
    return 0


def uninstall_timer(
    cache_dir: Path,
    *,
    unit_dir: Path | None = None,
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> int:
    """Disable the timer, remove its units and delete the audio cache."""
    unit_dir = unit_dir or (Path.home() / ".config" / "systemd" / "user")
    run(
        ["systemctl", "--user", "disable", "--now", "hourly.timer"],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for name in ("hourly.timer", "hourly.service"):
        (unit_dir / name).unlink(missing_ok=True)
    run(["systemctl", "--user", "daemon-reload"], check=False)
    shutil.rmtree(cache_dir, ignore_errors=True)
    print("Timer and audio cache removed.", flush=True)
    return 0
