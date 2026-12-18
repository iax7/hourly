import contextlib
import datetime as dt
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hourly.config import parse_clock, parse_interval, parse_quiet
from hourly.scheduler import (
    in_quiet_hours,
    install_timer,
    next_boundary,
    run_every,
    uninstall_timer,
)


class TestParsers(unittest.TestCase):
    def test_intervals(self):
        for valid in (15, 30, 60):
            self.assertEqual(parse_interval(str(valid)), valid)
        for invalid in ("0", "10", "20", "45", "120", "abc", ""):
            with self.assertRaises(ValueError, msg=invalid):
                parse_interval(invalid)

    def test_quiet(self):
        self.assertEqual(parse_quiet("23-7"), (23, 7))
        self.assertEqual(parse_quiet(" 0-23 "), (0, 23))
        for invalid in ("23", "24-7", "7-25", "a-b", "23-7-1"):
            with self.assertRaises(ValueError, msg=invalid):
                parse_quiet(invalid)

    def test_clock(self):
        self.assertEqual(parse_clock("15:45"), (15, 45))
        self.assertEqual(parse_clock("0:05"), (0, 5))
        for invalid in ("24:00", "12:60", "1", "12:5", "12:5a"):
            with self.assertRaises(ValueError, msg=invalid):
                parse_clock(invalid)


class TestQuiet(unittest.TestCase):
    def test_none(self):
        self.assertFalse(in_quiet_hours(None, 3))

    def test_normal(self):
        quiet = (9, 17)
        self.assertFalse(in_quiet_hours(quiet, 8))
        self.assertTrue(in_quiet_hours(quiet, 9))
        self.assertTrue(in_quiet_hours(quiet, 16))
        self.assertFalse(in_quiet_hours(quiet, 17))

    def test_cross_midnight(self):
        quiet = (23, 7)
        self.assertTrue(in_quiet_hours(quiet, 23))
        self.assertTrue(in_quiet_hours(quiet, 0))
        self.assertTrue(in_quiet_hours(quiet, 6))
        self.assertFalse(in_quiet_hours(quiet, 7))
        self.assertFalse(in_quiet_hours(quiet, 15))


class TestNextBoundary(unittest.TestCase):
    def test_60(self):
        self.assertEqual(
            next_boundary(dt.datetime(2026, 1, 1, 10, 20, 5), 60),
            dt.datetime(2026, 1, 1, 11, 0),
        )

    def test_30(self):
        self.assertEqual(
            next_boundary(dt.datetime(2026, 1, 1, 10, 20, 5), 30),
            dt.datetime(2026, 1, 1, 10, 30),
        )
        self.assertEqual(
            next_boundary(dt.datetime(2026, 1, 1, 10, 30, 0), 30),
            dt.datetime(2026, 1, 1, 11, 0),
        )

    def test_15(self):
        self.assertEqual(
            next_boundary(dt.datetime(2026, 1, 1, 10, 7, 59), 15),
            dt.datetime(2026, 1, 1, 10, 15),
        )
        self.assertEqual(
            next_boundary(dt.datetime(2026, 1, 1, 10, 59, 59), 15),
            dt.datetime(2026, 1, 1, 11, 0),
        )

    def test_midnight(self):
        self.assertEqual(
            next_boundary(dt.datetime(2026, 1, 1, 23, 50), 15),
            dt.datetime(2026, 1, 2, 0, 0),
        )

    def test_invalid(self):
        with self.assertRaises(ValueError):
            next_boundary(dt.datetime(2026, 1, 1), 10)


class TestRunEvery(unittest.TestCase):
    def test_ticks_at_boundaries(self):
        clock = [dt.datetime(2026, 1, 1, 10, 7, 30)]
        ticks = []

        def sleep(seconds):
            clock[0] += dt.timedelta(seconds=seconds)

        def tick(hour, minute):
            ticks.append((hour, minute))
            if len(ticks) == 2:
                raise StopIteration

        with self.assertRaises(StopIteration):
            run_every(15, tick, now_fn=lambda: clock[0], sleep_fn=sleep)
        self.assertEqual(ticks, [(10, 15), (10, 30)])

    def test_skips_quiet_hours(self):
        clock = [dt.datetime(2026, 1, 1, 10, 14, 0)]
        ticks = []

        def sleep(seconds):
            clock[0] += dt.timedelta(seconds=seconds)

        def tick(hour, minute):
            ticks.append((hour, minute))
            if (hour, minute) == (11, 0):
                raise StopIteration

        with self.assertRaises(StopIteration):
            run_every(15, tick, quiet=(10, 11), now_fn=lambda: clock[0], sleep_fn=sleep)
        # 10:15, 10:30 and 10:45 fall inside quiet hours; 11:00 no longer does.
        self.assertEqual(ticks, [(11, 0)])


class TestSystemd(unittest.TestCase):
    def test_install_and_uninstall(self):
        with tempfile.TemporaryDirectory() as tmp:
            unit_dir = Path(tmp) / "units"
            cache_dir = Path(tmp) / "cache"
            cache_dir.mkdir()
            (cache_dir / "x.wav").write_bytes(b"x")
            calls = []

            def fake_run(args, **kwargs):
                calls.append(args)
                return mock.Mock(returncode=0)

            sink = io.StringIO()
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                rc = install_timer(
                    60, Path("/ruta con espacio/hourly"), unit_dir=unit_dir, run=fake_run
                )
                self.assertEqual(rc, 0)
                timer = (unit_dir / "hourly.timer").read_text()
                service = (unit_dir / "hourly.service").read_text()
                self.assertIn("OnCalendar=*-*-* *:00:00", timer)
                self.assertIn("every 60 minutes", timer)
                self.assertIn('ExecStart="/ruta con espacio/hourly"', service)
                self.assertIn(["systemctl", "--user", "enable", "--now", "hourly.timer"], calls)

                rc = install_timer(15, Path("/opt/hourly"), unit_dir=unit_dir, run=fake_run)
                self.assertEqual(rc, 0)
                timer = (unit_dir / "hourly.timer").read_text()
                self.assertIn("OnCalendar=*-*-* *:0/15:00", timer)
                self.assertIn("every 15 minutes", timer)
                self.assertIn("ExecStart=/opt/hourly", (unit_dir / "hourly.service").read_text())

                rc = uninstall_timer(cache_dir, unit_dir=unit_dir, run=fake_run)
                self.assertEqual(rc, 0)
                self.assertFalse((unit_dir / "hourly.timer").exists())
                self.assertFalse((unit_dir / "hourly.service").exists())
                self.assertFalse(cache_dir.exists())

    def test_enable_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            unit_dir = Path(tmp) / "units"
            results = iter([0, 1])

            def fake_run(args, **kwargs):
                return mock.Mock(returncode=next(results))

            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
                io.StringIO()
            ):
                rc = install_timer(30, Path("/opt/hourly"), unit_dir=unit_dir, run=fake_run)
            self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
