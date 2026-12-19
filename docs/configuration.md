# Configuration

Preferences live in TOML files, not in CLI flags; the command line only
carries actions. They are read in increasing order of priority:

1. Built-in defaults.
2. Repo `config.toml` at the repository root (only when running from a clone
   with `./hourly` or `python -m hourly`; never for an installed package).
3. `~/.config/hourly/config.toml` (or `$XDG_CONFIG_HOME/hourly/config.toml`).
4. `HOURLY_*` environment variables.

Edit the repo's `config.toml` and the next run picks the change up, no
reinstall needed. Your user file only needs the keys you want to override;
every key is optional and falls back to its default:

```toml
# ~/.config/hourly/config.toml (same keys as the repo's config.toml)
engine = "edge"              # auto | piper | espeak | edge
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
```

| Key | Default | Effect |
| --- | --- | --- |
| `engine` | `"auto"` | `auto`, `piper`, `espeak` or `edge` |
| `piper_model` | unset | Piper `.onnx` model path |
| `voice` | `"es-419+f3"` | espeak-ng voice |
| `edge_voice` | `"es-MX-DaliaNeural"` | Edge TTS voice |
| `rate` | `160` | espeak-ng words per minute (120–220) |
| `pitch` | `48` | espeak-ng pitch (0–99) |
| `amp` | `110` | espeak-ng volume (0–200) |
| `format` | `12` | `12` or `24` hour format |
| `lang` | `"es"` | Phrase language (`es`, `en`) |
| `quiet` | unset | Silent hours, e.g. `"23-7"` |
| `chime` | `true` | Chime before speaking |
| `cache` | `"auto"` | `auto` (slow engines only), `on` or `off` |

`HOURLY_*` environment variables override files for one-off runs, tests or
systemd overrides: `HOURLY_ENGINE`, `HOURLY_PIPER_MODEL`, `HOURLY_VOICE`,
`HOURLY_EDGE_VOICE`, `HOURLY_RATE`, `HOURLY_PITCH`, `HOURLY_AMP`,
`HOURLY_FORMAT`, `HOURLY_LANG`, `HOURLY_QUIET`, `HOURLY_CHIME`,
`HOURLY_CACHE`. Booleans accept `1/true/yes/on` and `0/false/no/off`; blank
variables are ignored.

`HOURLY_CONFIG=/path/to/file.toml` replaces both file layers with that file
(handy for tests and experiments); `HOURLY_CONFIG=` (empty) disables config
files entirely and leaves defaults + `HOURLY_*`. A malformed file, unknown
key or out-of-range value is reported as an error (`hourly: ...`, exit code
2). `./hourly --check` shows the config files in use and effective values.

## Audio cache

Loading Piper's model on every announcement takes 1.5–2 seconds; `espeak-ng`
takes milliseconds, and `edge` needs a network round-trip per clip. The cache
is decided automatically from the engine:

- **espeak-ng** (fast): no cache; the clip is synthesized and played right away.
- **Piper and edge** (slow): cache enabled automatically. Clips live in
  `~/.cache/hourly/<interval>/HHMM.<ext>` (`.wav` for Piper and espeak,
  `.mp3` for edge) and later plays are instant. Times not pre-generated are
  generated on demand and cached too: `15:45` lands in `15/` and `15:47` in
  `on-demand/`; all folders are checked on playback.
- `cache = "on"` / `cache = "off"` forces the behaviour.

Each interval folder stores in `.key` a fingerprint of engine, model (path,
mtime and size), voice, parameters, format, locale and source code. If any
of those change, its clips are deleted and regenerated automatically. The 24
WAV files in `60` take about 2 MB. Delete the cache with
`rm -rf ~/.cache/hourly`.

`--pregen [N]` accepts 15, 30 or 60 (default 60): 24 clips on the hour, 48
half-hourly, 96 quarter-hourly. Even with the 12-hour format there are 24
hourly clips, because each hour includes its part of the day. With Piper the
whole batch loads the model once (`--output-dir`); Edge fetches clips in
parallel. The chime is a small deterministic WAV synthesized by `hourly`
itself and created in `~/.cache/hourly/chime.wav` on first use (also during
`--pregen` or `--install`, skipped when `chime = false`).
