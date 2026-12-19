import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hourly.announce import Announcer
from hourly.cache import AudioCache
from hourly.config import Config
from hourly.engines.base import Detection, Engine

HOURLY = ROOT / "hourly"


class FakeEngine(Engine):
    slow = True

    def __init__(self):
        self.name = "fake"
        self.calls = []

    def detect(self):
        return Detection(True)

    def fingerprint(self):
        return "fake|1"

    def synth(self, text, dest):
        self.calls.append(text)
        dest.write_bytes(b"RIFF" + text.encode())
        return True


class TestAnnouncer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cfg = Config(chime=False)
        self.engine = FakeEngine()

    def tearDown(self):
        self.tmp.cleanup()

    def _announcer(self, cache):
        return Announcer(
            self.cfg,
            self.engine,
            None,
            "pw-play",
            cache,
            self.root / "chime.wav",
            stream=io.StringIO(),
            error_stream=io.StringIO(),
        )

    @mock.patch("hourly.announce.play", return_value=True)
    def test_with_cache_reuses_wav(self, fake_play):
        cache = AudioCache(self.root / "cache", "fp")
        announcer = self._announcer(cache)

        announcer.announce(15, 45)
        announcer.announce(15, 45)

        self.assertEqual(len(self.engine.calls), 1)
        self.assertEqual(
            announcer.out.getvalue().splitlines(),
            [
                "Son las cuatro menos cuarto de la tarde",
                "Son las cuatro menos cuarto de la tarde",
            ],
        )
        played = [call.args[1] for call in fake_play.call_args_list]
        self.assertEqual(played[0], cache.lookup(15, 45))
        self.assertEqual(played[1], cache.lookup(15, 45))

    @mock.patch("hourly.announce.play", return_value=True)
    def test_chime_plays_before_phrase(self, fake_play):
        self.cfg.chime = True
        announcer = self._announcer(None)
        announcer.announce(15, 45)
        chime = self.root / "chime.wav"
        self.assertTrue(chime.is_file())
        played = [call.args[1] for call in fake_play.call_args_list]
        self.assertEqual(played[0], chime)
        self.assertEqual(len(played), 2)

    @mock.patch("hourly.announce.play", return_value=True)
    def test_cache_miss_engine_failure_tries_fallback_once(self, fake_play):
        class FailingEngine(FakeEngine):
            def synth(self, text, dest):
                self.calls.append(text)
                return False

        engine = FailingEngine()
        fallback = FakeEngine()
        cache = AudioCache(self.root / "cache", "fp")
        announcer = Announcer(
            self.cfg,
            engine,
            fallback,
            "pw-play",
            cache,
            self.root / "chime.wav",
            stream=io.StringIO(),
            error_stream=io.StringIO(),
        )
        announcer.announce(15, 45)
        self.assertEqual(len(engine.calls), 1)
        self.assertEqual(len(fallback.calls), 1)
        self.assertIn("using fake", announcer.err.getvalue())
        self.assertEqual(len(fake_play.call_args_list), 1)

    @mock.patch("hourly.announce.play", return_value=True)
    def test_fallback_chain_uses_next_engine(self, fake_play):
        class FailingEngine(FakeEngine):
            def synth(self, text, dest):
                self.calls.append(text)
                return False

        engine = FailingEngine()
        piper = FailingEngine()
        espeak = FakeEngine()
        announcer = Announcer(
            self.cfg,
            engine,
            piper,
            "pw-play",
            None,
            self.root / "chime.wav",
            extra_fallbacks=(espeak,),
            stream=io.StringIO(),
            error_stream=io.StringIO(),
        )
        announcer.announce(15, 45)
        self.assertEqual(len(engine.calls), 1)
        self.assertEqual(len(piper.calls), 1)
        self.assertEqual(len(espeak.calls), 1)
        self.assertIn("using fake", announcer.err.getvalue())
        self.assertEqual(len(fake_play.call_args_list), 1)

    @mock.patch("hourly.announce.play", return_value=True)
    def test_without_cache_uses_temp_and_removes_it(self, fake_play):
        announcer = self._announcer(None)
        announcer.announce(15, 45)
        self.assertEqual(len(self.engine.calls), 1)
        played = fake_play.call_args.args[1]
        self.assertFalse(played.exists())
        self.assertFalse((self.root / "cache").exists())

    @mock.patch("hourly.announce.play", return_value=True)
    def test_dry_run_only_prints(self, fake_play):
        self.cfg.dry_run = True
        announcer = self._announcer(AudioCache(self.root / "cache", "fp"))
        announcer.announce(12, 0)
        self.assertEqual(
            announcer.out.getvalue().strip(),
            "Son las doce en punto del mediodía",
        )
        self.assertEqual(self.engine.calls, [])
        fake_play.assert_not_called()


class TestCommandLine(unittest.TestCase):
    def run_hourly(self, *args, env=None):
        full_env = {k: v for k, v in os.environ.items() if not k.startswith("HOURLY_")}
        full_env["HOURLY_PIPER_MODEL"] = "/nonexistent"  # force espeak in --check
        full_env["HOURLY_CONFIG"] = ""  # ignore config.toml in the repo and user
        if env:
            full_env.update(env)
        with tempfile.TemporaryDirectory() as cfg_home:
            full_env.setdefault("XDG_CONFIG_HOME", cfg_home)
            return subprocess.run(
                [str(HOURLY), *args],
                capture_output=True,
                text=True,
                env=full_env,
                timeout=30,
            )

    def test_dry_run(self):
        result = self.run_hourly("-n", "15:45")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "Son las cuatro menos cuarto de la tarde")

    def test_format_24(self):
        result = self.run_hourly("-n", "18:05", env={"HOURLY_FORMAT": "24"})
        self.assertEqual(result.stdout.strip(), "Son las dieciocho y cinco")

    def test_every_rejects_other_intervals(self):
        for bad in ("10", "45", "1", "0", "120"):
            result = self.run_hourly("--every", bad)
            self.assertEqual(result.returncode, 2, bad)
        for bad in ("10", "45", "120"):
            self.assertEqual(self.run_hourly("--pregen", bad).returncode, 2, bad)
            self.assertEqual(self.run_hourly("--install", bad).returncode, 2, bad)

    def test_help_lists_actions_and_config(self):
        result = self.run_hourly("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("(15, 30 or 60)", result.stdout)
        self.assertIn("--install", result.stdout)
        self.assertIn("config.toml", result.stdout)

    def test_preferences_are_not_flags(self):
        for flag in ("--format", "--engine", "--cache", "--quiet"):
            result = self.run_hourly(flag, "24")
            self.assertEqual(result.returncode, 2, flag)

    def test_check_espeak_and_cache_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_hourly(
                "--check",
                env={"HOURLY_ENGINE": "espeak", "XDG_CACHE_HOME": tmp},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("engine      : espeak-ng", result.stdout)
            self.assertIn("disabled", result.stdout)

    def test_check_piper_cache_auto(self):
        result = self.run_hourly("--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        # without a valid model it falls back to espeak, but must explain why
        self.assertIn("reason", result.stdout)

    def test_install_pregen_always_for_fast_engine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            bindir = root / "bin"
            bindir.mkdir(parents=True)
            systemctl = bindir / "systemctl"
            systemctl.write_text("#!/bin/sh\nexit 0\n")
            systemctl.chmod(0o755)
            env = {
                "HOME": str(home),
                "XDG_CACHE_HOME": str(root / "cache"),
                "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
                "HOURLY_ENGINE": "espeak",
            }
            result = self.run_hourly("--install", "60", env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Cache ready: 24/24 clips", result.stdout)
            self.assertTrue((root / "cache" / "hourly" / "60" / "0000.wav").is_file())
            self.assertTrue((root / "cache" / "hourly" / "chime.wav").is_file())
            self.assertTrue(
                (home / ".config" / "systemd" / "user" / "hourly.timer").is_file()
            )

    def test_config_file_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_dir = Path(tmp) / "hourly"
            cfg_dir.mkdir()
            cfg_file = cfg_dir / "config.toml"
            cfg_file.write_text('format = 24\n', encoding="utf-8")
            env = {"HOURLY_CONFIG": str(cfg_file)}
            result = self.run_hourly("-n", "18:05", env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "Son las dieciocho y cinco")
            check = self.run_hourly("--check", env=env)
            self.assertEqual(check.returncode, 0, check.stderr)
            self.assertIn(f"config      : {cfg_file}", check.stdout)
            self.assertIn("format      : 24h", check.stdout)

    def test_unknown_option(self):
        result = self.run_hourly("--nope")
        self.assertEqual(result.returncode, 2)

    def test_chime_plays_before_phrase(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bindir = root / "bin"
            bindir.mkdir()
            played = root / "played.log"
            player = bindir / "pw-play"
            player.write_text(f'#!/bin/sh\necho "$1" >> "{played}"\n')
            player.chmod(0o755)
            env = {
                "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
                "XDG_CACHE_HOME": str(root / "cache"),
                "HOURLY_ENGINE": "espeak",
            }
            result = self.run_hourly("15:45", env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                result.stdout.strip(), "Son las cuatro menos cuarto de la tarde"
            )
            chime = root / "cache" / "hourly" / "chime.wav"
            self.assertTrue(chime.is_file())
            lines = played.read_text().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(lines[0], str(chime))
            self.assertTrue(Path(lines[1]).name.startswith("hourly-"))
            self.assertFalse(Path(lines[1]).exists())

    def test_check_edge_engine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bindir = root / "bin"
            bindir.mkdir()
            edge = bindir / "edge-tts"
            edge.write_text("#!/bin/sh\nexit 0\n")
            edge.chmod(0o755)
            env = {
                "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
                "HOURLY_ENGINE": "edge",
                "HOURLY_EDGE_VOICE": "es-AR-ElenaNeural",
            }
            result = self.run_hourly("--check", env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("engine      : edge (Microsoft Read Aloud)", result.stdout)
            self.assertIn(f"backend     : cli: {edge}", result.stdout)
            self.assertIn("voice       : es-AR-ElenaNeural", result.stdout)
            self.assertIn("enabled", result.stdout)

    def test_edge_engine_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bindir = root / "bin"
            bindir.mkdir()
            player_log = root / "played.log"
            edge_log = root / "edge.log"

            pw_play = bindir / "pw-play"
            pw_play.write_text(f'#!/bin/sh\necho "$1" >> "{player_log}"\n')
            pw_play.chmod(0o755)

            edge = bindir / "edge-tts"
            edge.write_text(
                "#!/bin/sh\n"
                'out=""; text=""\n'
                "while [ $# -gt 0 ]; do\n"
                '  case "$1" in\n'
                '    --write-media) out="$2"; shift 2 ;;\n'
                '    --text) text="$2"; shift 2 ;;\n'
                "    *) shift ;;\n"
                "  esac\n"
                "done\n"
                f'echo "$text" >> "{edge_log}"\n'
                "printf 'MP3:%s' \"$text\" > \"$out\"\n"
            )
            edge.chmod(0o755)

            env = {
                "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
                "XDG_CACHE_HOME": str(root / "cache"),
                "HOURLY_ENGINE": "edge",
                "HOURLY_CHIME": "0",
            }
            phrase = "Son las cuatro menos cuarto de la tarde"

            first = self.run_hourly("15:45", env=env)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(first.stdout.strip(), phrase)

            cached = root / "cache" / "hourly" / "15" / "1545.mp3"
            self.assertTrue(cached.is_file())
            self.assertEqual(cached.read_bytes(), f"MP3:{phrase}".encode())
            self.assertEqual(edge_log.read_text().splitlines(), [phrase])
            self.assertEqual(player_log.read_text().splitlines(), [str(cached)])

            second = self.run_hourly("15:45", env=env)
            self.assertEqual(second.returncode, 0, second.stderr)
            # second run is served from the cache: edge-tts is not called again
            self.assertEqual(edge_log.read_text().splitlines(), [phrase])
            self.assertEqual(
                player_log.read_text().splitlines(), [str(cached), str(cached)]
            )


if __name__ == "__main__":
    unittest.main()
