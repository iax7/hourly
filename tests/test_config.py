import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hourly.config import config_path, load_config, repo_config_path


class TestConfig(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.env = {
            "HOME": str(self.root / "home"),
            "XDG_CONFIG_HOME": str(self.root / "config"),
        }
        self.path = self.root / "config" / "hourly" / "config.toml"
        self.repo_path = self.root / "repo" / "config.toml"
        patcher = mock.patch(
            "hourly.config.repo_config_path", return_value=self.repo_path
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, text: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text, encoding="utf-8")

    def test_defaults_without_file(self):
        cfg = load_config(self.env)
        self.assertEqual(cfg.engine, "auto")
        self.assertIsNone(cfg.piper_model)
        self.assertEqual(cfg.voice, "es-419+f3")
        self.assertEqual(cfg.edge_voice, "es-MX-DaliaNeural")
        self.assertEqual(cfg.rate, 160)
        self.assertEqual(cfg.pitch, 48)
        self.assertEqual(cfg.amp, 110)
        self.assertEqual(cfg.fmt, 12)
        self.assertEqual(cfg.lang, "es")
        self.assertIsNone(cfg.quiet)
        self.assertTrue(cfg.chime)
        self.assertEqual(cfg.cache, "auto")

    def test_file_values(self):
        self.write(
            'engine = "edge"\n'
            'piper_model = "~/models/es.onnx"\n'
            'voice = "es+m3"\n'
            'edge_voice = "es-AR-ElenaNeural"\n'
            "rate = 180\n"
            "pitch = 60\n"
            "amp = 150\n"
            "format = 24\n"
            'lang = "en"\n'
            'quiet = "23-7"\n'
            "chime = false\n"
            'cache = "on"\n'
        )
        cfg = load_config(self.env)
        self.assertEqual(cfg.engine, "edge")
        self.assertEqual(cfg.piper_model, Path("~/models/es.onnx").expanduser())
        self.assertEqual(cfg.voice, "es+m3")
        self.assertEqual(cfg.edge_voice, "es-AR-ElenaNeural")
        self.assertEqual(cfg.rate, 180)
        self.assertEqual(cfg.pitch, 60)
        self.assertEqual(cfg.amp, 150)
        self.assertEqual(cfg.fmt, 24)
        self.assertEqual(cfg.lang, "en")
        self.assertEqual(cfg.quiet, (23, 7))
        self.assertFalse(cfg.chime)
        self.assertEqual(cfg.cache, "on")

    def test_env_overrides_file(self):
        self.write('engine = "piper"\nformat = 12\nchime = false\n')
        cfg = load_config({
            **self.env,
            "HOURLY_ENGINE": "espeak",
            "HOURLY_FORMAT": "24",
            "HOURLY_CHIME": "true",
        })
        self.assertEqual(cfg.engine, "espeak")
        self.assertEqual(cfg.fmt, 24)
        self.assertTrue(cfg.chime)

    def test_blank_env_is_ignored(self):
        self.write('engine = "espeak"\n')
        cfg = load_config({**self.env, "HOURLY_ENGINE": "  "})
        self.assertEqual(cfg.engine, "espeak")

    def test_unknown_key(self):
        self.write("pith = 50\n")
        with self.assertRaisesRegex(ValueError, "unknown option: pith"):
            load_config(self.env)

    def test_wrong_types(self):
        for text, pattern in (
            ('rate = "fast"', "rate must be an integer"),
            ("rate = true", "rate must be an integer"),
            ('chime = "yes"', "chime must be true or false"),
            ("engine = 1", "engine must be a string"),
            ("quiet = 23", "quiet must be a string"),
            ("piper_model = 3", "piper_model must be a string"),
        ):
            with self.subTest(text=text):
                self.write(text + "\n")
                with self.assertRaisesRegex(ValueError, pattern):
                    load_config(self.env)

    def test_invalid_values(self):
        for text, pattern in (
            ('engine = "other"', "unknown engine"),
            ("format = 13", "invalid format"),
            ('lang = "fr"', "unknown language"),
            ('cache = "sometimes"', "invalid cache mode"),
            ("rate = 500", "rate out of range"),
            ("pitch = -1", "pitch out of range"),
            ("amp = 500", "amp out of range"),
            ('edge_voice = " "', "edge_voice cannot be empty"),
            ('quiet = "25-7"', "hours out of range"),
        ):
            with self.subTest(text=text):
                self.write(text + "\n")
                with self.assertRaisesRegex(ValueError, pattern):
                    load_config(self.env)

    def test_bad_toml(self):
        self.write("engine = \n")
        with self.assertRaisesRegex(ValueError, "invalid TOML"):
            load_config(self.env)

    def test_env_errors(self):
        with self.assertRaisesRegex(ValueError, "HOURLY_RATE must be an integer"):
            load_config({**self.env, "HOURLY_RATE": "fast"})
        with self.assertRaisesRegex(ValueError, "HOURLY_CHIME must be true or false"):
            load_config({**self.env, "HOURLY_CHIME": "maybe"})
        with self.assertRaisesRegex(ValueError, "HOURLY_QUIET"):
            load_config({**self.env, "HOURLY_QUIET": "nope"})

    def test_config_path(self):
        self.assertEqual(config_path(self.env), self.path)
        home_env = {"HOME": str(self.root / "home")}
        self.assertEqual(
            config_path(home_env),
            self.root / "home" / ".config" / "hourly" / "config.toml",
        )

    def test_repo_config_is_the_base_layer(self):
        self.repo_path.parent.mkdir(parents=True)
        self.repo_path.write_text('engine = "piper"\nformat = 24\n')
        cfg = load_config(self.env)
        self.assertEqual(cfg.engine, "piper")
        self.assertEqual(cfg.fmt, 24)

    def test_user_config_overrides_repo_config(self):
        self.repo_path.parent.mkdir(parents=True)
        self.repo_path.write_text('engine = "piper"\nformat = 24\nchime = false\n')
        self.path.parent.mkdir(parents=True)
        self.path.write_text('engine = "edge"\n')
        cfg = load_config(self.env)
        self.assertEqual(cfg.engine, "edge")  # from user
        self.assertEqual(cfg.fmt, 24)         # inherited from repo
        self.assertFalse(cfg.chime)           # inherited from repo

    def test_env_overrides_both_files(self):
        self.repo_path.parent.mkdir(parents=True)
        self.repo_path.write_text('engine = "piper"\n')
        self.path.parent.mkdir(parents=True)
        self.path.write_text('engine = "edge"\n')
        cfg = load_config({**self.env, "HOURLY_ENGINE": "espeak"})
        self.assertEqual(cfg.engine, "espeak")

    def test_config_env_replaces_both_files(self):
        self.repo_path.parent.mkdir(parents=True)
        self.repo_path.write_text('engine = "piper"\n')
        self.path.parent.mkdir(parents=True)
        self.path.write_text('engine = "edge"\n')
        explicit = self.root / "custom.toml"
        explicit.write_text('lang = "en"\n')
        cfg = load_config({**self.env, "HOURLY_CONFIG": str(explicit)})
        self.assertEqual(cfg.engine, "auto")  # repo and user ignored
        self.assertEqual(cfg.lang, "en")

    def test_empty_config_env_disables_files(self):
        self.repo_path.parent.mkdir(parents=True)
        self.repo_path.write_text('engine = "piper"\n')
        self.path.parent.mkdir(parents=True)
        self.path.write_text('engine = "edge"\n')
        cfg = load_config({**self.env, "HOURLY_CONFIG": ""})
        self.assertEqual(cfg.engine, "auto")

    def test_missing_explicit_config_is_an_error(self):
        missing = self.root / "nope.toml"
        with self.assertRaisesRegex(ValueError, "HOURLY_CONFIG: file not found"):
            load_config({**self.env, "HOURLY_CONFIG": str(missing)})

    def test_repo_config_loaded_before_user_in_check_summary(self):
        from hourly.config import config_summary

        self.repo_path.parent.mkdir(parents=True)
        self.repo_path.write_text('engine = "piper"\n')
        self.path.parent.mkdir(parents=True)
        self.path.write_text('engine = "edge"\n')
        summary = config_summary(self.env)
        self.assertEqual(summary, f"{self.repo_path}, {self.path}")


class TestCheckoutConfig(unittest.TestCase):
    def test_checkout_repo_config_is_shipped_and_valid(self):
        self.assertEqual(repo_config_path(), ROOT / "config.toml")
        self.assertTrue((ROOT / "config.toml").is_file())
        cfg = load_config({
            "HOME": str(Path(self._tempdir())),
            "HOURLY_CONFIG": str(ROOT / "config.toml"),
        })
        self.assertEqual(cfg.fmt, 12)
        self.assertEqual(cfg.lang, "es")
        self.assertEqual(cfg.engine, "auto")

    def _tempdir(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return tmp.name


if __name__ == "__main__":
    unittest.main()
