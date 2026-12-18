import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hourly.cache import AudioCache, cache_enabled, period_for_slot
from hourly.config import Config
from hourly.engines.base import Detection, Engine


class FakeEngine(Engine):
    slow = True

    def __init__(self, name="fake", slow=True):
        self.name = name
        self.slow = slow
        self.calls = []
        self.batch_calls = 0

    def detect(self):
        return Detection(True)

    def fingerprint(self):
        return f"{self.name}|v1"

    def synth(self, text, dest):
        self.calls.append(text)
        dest.write_bytes(b"RIFF" + text.encode())
        return True

    def synth_many(self, items):
        self.batch_calls += 1
        return super().synth_many(items)


class FakeMp3Engine(FakeEngine):
    extension = "mp3"


class TestPolicy(unittest.TestCase):
    def test_auto_uses_engine_speed(self):
        slow = FakeEngine(slow=True)
        fast = FakeEngine(slow=False)
        cfg = Config()
        self.assertTrue(cache_enabled(cfg, slow))
        self.assertFalse(cache_enabled(cfg, fast))

    def test_overrides(self):
        slow = FakeEngine(slow=True)
        fast = FakeEngine(slow=False)
        self.assertFalse(cache_enabled(Config(cache="off"), slow))
        self.assertTrue(cache_enabled(Config(cache="on"), fast))

    def test_period_for_slot(self):
        self.assertEqual(period_for_slot(0), "60")
        self.assertEqual(period_for_slot(30), "30")
        self.assertEqual(period_for_slot(15), "15")
        self.assertEqual(period_for_slot(45), "15")
        self.assertEqual(period_for_slot(47), "on-demand")


class TestAudioCache(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cache = AudioCache(self.root, "fp1")
        self.engine = FakeEngine()

    def tearDown(self):
        self.tmp.cleanup()

    def test_get_then_hit(self):
        path = self.cache.get("15", 15, 45, "phrase", self.engine)
        self.assertIsNotNone(path)
        self.assertEqual(path, self.root / "15" / "1545.wav")
        self.assertTrue(path.is_file())
        self.assertEqual(self.engine.calls, ["phrase"])

        again = self.cache.get("15", 15, 45, "phrase", self.engine)
        self.assertEqual(again, path)
        self.assertEqual(self.engine.calls, ["phrase"])

    def test_lookup_any_period(self):
        self.cache.get("on-demand", 15, 47, "phrase", self.engine)
        self.assertEqual(self.cache.lookup(15, 47), self.root / "on-demand" / "1547.wav")
        self.assertIsNone(self.cache.lookup(15, 45))

    def test_fingerprint_change_clears(self):
        self.cache.get("60", 15, 0, "phrase", self.engine)
        old = self.root / "60" / "1500.wav"
        self.assertTrue(old.is_file())

        fresh = AudioCache(self.root, "fp2")
        self.assertIsNone(fresh.lookup(15, 0))
        fresh.get("60", 15, 0, "phrase", self.engine)
        self.assertEqual(len(self.engine.calls), 2)
        self.assertTrue(old.is_file())

    def test_stale_wavs_removed_when_fingerprint_changes(self):
        directory = self.root / "60"
        directory.mkdir(parents=True)
        (directory / ".key").write_text("vieja-huella\n")
        (directory / "1500.wav").write_bytes(b"viejo")
        (directory / "1600.wav").write_bytes(b"viejo")

        fresh = AudioCache(self.root, "fp2")
        fresh._prepare("60")
        self.assertFalse((directory / "1500.wav").exists())
        self.assertFalse((directory / "1600.wav").exists())
        self.assertEqual((directory / ".key").read_text().strip(), "fp2")

    def test_same_fingerprint_keeps_wavs(self):
        directory = self.root / "60"
        self.cache.get("60", 15, 0, "phrase", self.engine)
        self.cache._prepare("60")
        self.assertTrue((directory / "1500.wav").is_file())
        self.assertEqual(len(self.engine.calls), 1)

    def test_pregen_counts(self):
        for interval, expected in ((60, 24), (30, 48), (15, 96)):
            with self.subTest(interval=interval):
                self.engine.calls.clear()
                self.engine.batch_calls = 0
                ready, total = self.cache.pregen(
                    interval, lambda h, m: f"{h:02d}:{m:02d}", self.engine
                )
                self.assertEqual((ready, total), (expected, expected))
                self.assertEqual(self.engine.batch_calls, 1)
                self.assertEqual(len(self.engine.calls), expected)

        # second pass: nothing is synthesized
        self.engine.calls.clear()
        ready, total = self.cache.pregen(60, lambda h, m: "x", self.engine)
        self.assertEqual((ready, total), (24, 24))
        self.assertEqual(self.engine.calls, [])

    def test_log_called(self):
        messages = []
        self.cache.pregen(60, lambda h, m: "x", self.engine, log=messages.append)
        self.assertEqual(len(messages), 1)
        self.assertIn("24", messages[0])

    def test_mp3_extension(self):
        engine = FakeMp3Engine()
        path = self.cache.get("15", 15, 45, "phrase", engine)
        self.assertEqual(path, self.root / "15" / "1545.mp3")
        self.assertTrue(path.is_file())
        self.assertEqual(self.cache.lookup(15, 45), path)

        fresh = AudioCache(self.root, "fp2")
        fresh._prepare("15")
        self.assertFalse(path.exists())

    def test_pregen_mp3_uses_engine_extension(self):
        engine = FakeMp3Engine()
        ready, total = self.cache.pregen(60, lambda h, m: "x", engine)
        self.assertEqual((ready, total), (24, 24))
        self.assertTrue((self.root / "60" / "0000.mp3").is_file())
        self.assertFalse((self.root / "60" / "0000.wav").exists())


if __name__ == "__main__":
    unittest.main()
