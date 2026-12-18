import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hourly.chime import CHIME_VERSION, ensure_chime


class TestChime(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_generates_valid_wav(self):
        path = self.dir / "cache" / "chime.wav"
        self.assertTrue(ensure_chime(path))
        with wave.open(str(path), "rb") as wav:
            self.assertEqual(wav.getnchannels(), 1)
            self.assertEqual(wav.getframerate(), 44100)
            self.assertEqual(wav.getsampwidth(), 2)
            self.assertGreater(wav.getnframes(), 44100)
        self.assertEqual(
            path.with_suffix(".key").read_text(), f"v{CHIME_VERSION}\n"
        )

    def test_reuses_current_chime(self):
        path = self.dir / "chime.wav"
        self.assertTrue(ensure_chime(path))
        mtime = path.stat().st_mtime_ns
        self.assertTrue(ensure_chime(path))
        self.assertEqual(path.stat().st_mtime_ns, mtime)

    def test_regenerates_stale_chime(self):
        path = self.dir / "chime.wav"
        path.write_bytes(b"old chime")
        path.with_suffix(".key").write_text("v1\n")
        self.assertTrue(ensure_chime(path))
        self.assertGreater(path.stat().st_size, len(b"old chime"))
        self.assertEqual(
            path.with_suffix(".key").read_text(), f"v{CHIME_VERSION}\n"
        )


if __name__ == "__main__":
    unittest.main()
