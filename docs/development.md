# Development

## Tests

```sh
python3 -m unittest discover -s tests
```

## Architecture

```
hourly                   executable launcher (adds src/ to the path)
config.toml              baseline preferences for the checkout
pyproject.toml           packaging; `pipx install .` or `uv tool install .`
src/hourly/
  cli.py                 arguments and action orchestration
  config.py              Config, load_config (config.toml + HOURLY_*), validators
  phrases.py             builds the phrase from a locale (phrase_for, Locale)
  locales/es.toml        Spanish wording: number words, day parts, templates
  locales/en.toml        English wording (same keys as es.toml)
  audio.py               player detection and audio playback
  chime.py               chime synthesis and its tuning constants
  cache.py               AudioCache, invalidation fingerprint and auto policy
  announce.py            announcement: phrase → chime → cache → fallback
  scheduler.py           --every loop and systemd units
  engines/
    base.py              Engine interface (synth, synth_many, fingerprint…)
    espeak.py            espeak-ng engine (fast, no cache by default)
    piper.py             Piper engine (slow, batch synthesis via --output-dir)
    edge.py              online Edge TTS engine (MP3, needs edge-tts)
    __init__.py          ENGINES registry and engine selection (resolve)
tests/                   unittest suite (phrases, cache, CLI, config, systemd)
```

## Adding an engine

An engine only needs to know how to turn text into a WAV (or MP3) file:

1. Create `src/hourly/engines/myengine.py` with a class inheriting from
   `Engine` that declares `name`, `label`, `slow` (if slow, the cache turns on
   automatically), `extension` (`"wav"` by default, `"mp3"` if the engine
   returns MP3) and implements `detect()`, `fingerprint()` and
   `synth(text, dest)`; optionally `synth_many()` for batches, `info()` for
   `--check` and `speak_direct()` to speak without a file.
2. Register it in `ENGINES` in `src/hourly/engines/__init__.py`.
3. If it needs its own options, add them to `Config`, to `FILE_KEYS` and
   `ENV_KEYS` in `config.py`, and validate them in `validate_config`.

`--check`, the cache, the announcer and the fallbacks pick it up with no
further changes.

## Files

| File | What it is |
| --- | --- |
| `hourly` | Executable launcher for the project |
| `src/hourly/` | Program code (see Architecture) |
| `tests/` | Tests (`unittest`) |
| `pyproject.toml` | Metadata for installing with pipx/uv/pip |
| `config.toml` | Baseline preferences for the checkout (ignored by installed copies); read live on every `./hourly` run |
| `~/.config/hourly/config.toml` | Optional user preferences overriding the repo file; `HOURLY_*` env vars override both |
| `~/.cache/hourly/` | Pre-generated clips (`.wav` or `.mp3`) and `chime.wav` (can be deleted; it regenerates itself) |

## Uninstall

```sh
./hourly --uninstall
rm -rf ~/.cache/hourly
rm -f ~/.cache/yay/piper-tts/*.pkg.tar.zst   # only if you built the AUR package
```
