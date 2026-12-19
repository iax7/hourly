import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hourly.config import Config
from hourly.engines import engine_names, resolve
from hourly.engines.base import Detection
from hourly.engines.edge import EdgeEngine

FAKE_CLI = """#!/bin/sh
out=""
text=""
while [ $# -gt 0 ]; do
  case "$1" in
    --write-media) out="$2"; shift 2 ;;
    --text) text="$2"; shift 2 ;;
    *) shift ;;
  esac
done
if [ "$text" = "fail" ]; then exit 1; fi
printf 'MP3:%s' "$text" > "$out"
"""


def fake_module():
    class Communicate:
        def __init__(self, text, voice):
            self.text = text
            self.voice = voice

        async def stream(self):
            if self.text == "fail":
                raise RuntimeError("network down")
            if self.text == "empty":
                return
            yield {"type": "audio", "data": self.text.encode()}
            yield {"type": "audio", "data": b"|" + self.voice.encode()}

    return types.SimpleNamespace(Communicate=Communicate)


class TestEdgeModule(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        patcher = mock.patch.dict(sys.modules, {"edge_tts": fake_module()})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.engine = EdgeEngine()

    def test_registered(self):
        self.assertIn("edge", engine_names())
        self.assertEqual(EdgeEngine.extension, "mp3")
        self.assertTrue(EdgeEngine.slow)

    def test_detect_and_info(self):
        self.assertTrue(self.engine.detect().ok)
        self.assertEqual(self.engine.backend, "python module")
        self.assertIn(("backend", "python module"), self.engine.info())
        self.assertIn(("voice", "es-MX-DaliaNeural"), self.engine.info())
        self.assertEqual(self.engine.fingerprint(), "edge|python|es-MX-DaliaNeural")

    def test_synth_writes_audio(self):
        dest = self.dir / "out.mp3"
        self.assertTrue(self.engine.synth("hola", dest))
        self.assertEqual(dest.read_bytes(), b"hola|es-MX-DaliaNeural")

    def test_synth_failure(self):
        self.assertFalse(self.engine.synth("fail", self.dir / "a.mp3"))
        self.assertFalse(self.engine.synth("empty", self.dir / "b.mp3"))

    def test_synth_many_partial(self):
        items = [
            ("una", self.dir / "1.mp3"),
            ("fail", self.dir / "2.mp3"),
            ("tres", self.dir / "3.mp3"),
        ]
        self.assertEqual(self.engine.synth_many(items), 2)
        self.assertTrue((self.dir / "1.mp3").is_file())
        self.assertFalse((self.dir / "2.mp3").exists())
        self.assertTrue((self.dir / "3.mp3").is_file())

    def test_voice_override(self):
        engine = EdgeEngine("es-ES-ElviraNeural")
        dest = self.dir / "v.mp3"
        self.assertTrue(engine.synth("hola", dest))
        self.assertEqual(dest.read_bytes(), b"hola|es-ES-ElviraNeural")
        self.assertEqual(engine.fingerprint(), "edge|python|es-ES-ElviraNeural")


class TestEdgeCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        bindir = self.dir / "bin"
        bindir.mkdir()
        self.cli = bindir / "edge-tts"
        self.cli.write_text(FAKE_CLI)
        self.cli.chmod(0o755)
        for patcher in (
            mock.patch.dict(sys.modules, {"edge_tts": None}),
            mock.patch.dict(
                os.environ,
                {"PATH": f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}"},
            ),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.engine = EdgeEngine()

    def test_detect_cli_backend(self):
        self.assertTrue(self.engine.detect().ok)
        self.assertEqual(self.engine.backend, f"cli: {self.cli}")
        self.assertIn(("backend", f"cli: {self.cli}"), self.engine.info())
        self.assertEqual(
            self.engine.fingerprint(), f"edge|cli:{self.cli}|es-MX-DaliaNeural"
        )

    def test_synth_through_cli(self):
        dest = self.dir / "out.mp3"
        self.assertTrue(self.engine.synth("hola", dest))
        self.assertEqual(dest.read_bytes(), b"MP3:hola")
        self.assertFalse(self.engine.synth("fail", self.dir / "bad.mp3"))
        self.assertFalse((self.dir / "bad.mp3").exists())

    def test_synth_many_partial(self):
        items = [
            ("una", self.dir / "1.mp3"),
            ("fail", self.dir / "2.mp3"),
            ("tres", self.dir / "3.mp3"),
        ]
        self.assertEqual(self.engine.synth_many(items), 2)
        self.assertTrue((self.dir / "1.mp3").is_file())
        self.assertFalse((self.dir / "2.mp3").exists())

    def test_missing_everything(self):
        with mock.patch("hourly.engines.edge.shutil.which", return_value=None):
            engine = EdgeEngine()
            detection = engine.detect()
        self.assertFalse(detection.ok)
        self.assertIn("edge-tts is not installed", detection.detail)
        self.assertEqual(engine.backend, "not installed")
        self.assertEqual(engine.fingerprint(), "edge|none|es-MX-DaliaNeural")


class TestEdgeResolution(unittest.TestCase):
    def test_unavailable_falls_back_to_espeak(self):
        cfg = Config(engine="edge")

        def which(name):
            return "/usr/bin/espeak-ng" if name == "espeak-ng" else None

        with mock.patch.dict(sys.modules, {"edge_tts": None}), mock.patch(
            "hourly.engines.edge.shutil.which", side_effect=which
        ):
            resolved = resolve(cfg)
        self.assertEqual(resolved.engine.name, "espeak")
        self.assertTrue(resolved.ok)
        self.assertIn("Edge TTS", resolved.reason)
        self.assertIn("Edge TTS", resolved.warning)

    def test_available_is_used_with_espeak_fallback(self):
        cfg = Config(engine="edge", edge_voice="es-AR-ElenaNeural")
        with mock.patch.dict(sys.modules, {"edge_tts": fake_module()}), mock.patch(
            "hourly.engines.piper.PiperEngine.detect",
            return_value=Detection(False, "no piper"),
        ):
            resolved = resolve(cfg)
        self.assertEqual(resolved.engine.name, "edge")
        self.assertEqual(resolved.engine.voice, "es-AR-ElenaNeural")
        self.assertIsNotNone(resolved.fallback)
        self.assertEqual(resolved.fallback.name, "espeak")
        self.assertEqual(resolved.extra_fallbacks, ())
        self.assertEqual(resolved.reason, "")

    def test_available_prefers_piper_then_espeak_fallback(self):
        cfg = Config(engine="edge")
        with mock.patch.dict(sys.modules, {"edge_tts": fake_module()}), mock.patch(
            "hourly.engines.piper.PiperEngine.detect",
            return_value=Detection(True, "model"),
        ), mock.patch(
            "hourly.engines.espeak.EspeakEngine.detect",
            return_value=Detection(True),
        ):
            resolved = resolve(cfg)
        self.assertEqual(resolved.engine.name, "edge")
        self.assertEqual([engine.name for engine in resolved.fallbacks], ["piper", "espeak"])

    def test_auto_never_picks_edge(self):
        cfg = Config(engine="auto")
        with mock.patch.dict(sys.modules, {"edge_tts": fake_module()}), mock.patch(
            "hourly.engines.piper.PiperEngine.detect",
            return_value=Detection(False, "no piper"),
        ), mock.patch(
            "hourly.engines.espeak.EspeakEngine.detect",
            return_value=Detection(True),
        ):
            resolved = resolve(cfg)
        self.assertEqual(resolved.engine.name, "espeak")


if __name__ == "__main__":
    unittest.main()
