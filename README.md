# hourly

Announces the time out loud, macOS *Announce the Time* style: a soft chime
followed by the time spoken in natural Spanish.

```
$ ./hourly
Son las cuatro menos cuarto de la tarde
```

Written in Python 3 (standard library only on 3.11+, where `tomllib` is built
in; on 3.10 it uses the tiny `tomli` backport). It speaks with
[Piper](https://github.com/OHF-Voice/piper1-gpl) if installed with
a Spanish voice, otherwise with `espeak-ng`, or with Microsoft's online Edge
Read Aloud voices via the optional `edge-tts` package (no account or API key).
Playback goes through PipeWire, PulseAudio or ALSA (`pw-play`, `paplay` or
`aplay`).

## Requirements

- `python3` >= 3.10.
- A player: `pw-play` (PipeWire), `paplay` (PulseAudio) or `aplay` (ALSA).
- A speech engine: `espeak-ng` (minimum requirement) and, optionally, Piper
  with a Spanish model or the online `edge` engine.
- Optional: `edge-tts` >= 7.3.1 (`pip install edge-tts`) for the online
  engine, and `ffmpeg` only if you play `edge` MP3 clips through `aplay`.
- Optional: user `systemd` so the announcement runs on its own.

## Usage

```bash
./hourly                     # announce the current time
./hourly 15:45               # announce a concrete time (for testing)
./hourly --test              # show how several times would be said
./hourly -n                  # print the phrase without speaking
./hourly --check             # engine, voice, player, config file and cache in use
./hourly --pregen 60         # pre-generate the day's 24 clips into the cache
./hourly --every 60          # announce on the hour, every hour, in the foreground
./hourly --install 60        # pre-generate and install a systemd timer every hour
```

`--every`, `--pregen` and `--install` only accept **15, 30 or 60** minutes.
`--every` keeps running in the terminal; for a permanent setup use the systemd
timer.

## Configuration

Preferences live in TOML files, not in CLI flags; the command line only
carries actions. They are read, in increasing order of priority:

1. the built-in defaults,
2. the checked-in `config.toml` at the repository root (only when running
   from a clone with `./hourly` or `python -m hourly`; never for an installed
   package),
3. `~/.config/hourly/config.toml` (or `$XDG_CONFIG_HOME/hourly/config.toml`),
4. `HOURLY_*` environment variables.

Edit the repo's `config.toml` and the next run picks the change up, no
reinstall needed. Your `~/.config/hourly/config.toml` only needs the keys you
want to override; every key is optional and falls back to its default:

```toml
# ~/.config/hourly/config.toml (same keys as the repo's config.toml)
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
```

| Key | Default | Effect |
| --- | --- | --- |
| `engine` | `"auto"` | `auto` (Piper if available, otherwise espeak-ng), `piper`, `espeak` or `edge` |
| `piper_model` | unset | Piper `.onnx` model; searched automatically if unset |
| `voice` | `"es-419+f3"` | espeak-ng voice: `es-419` (Latin America), `es` (Spain), `+f3`/`+m3` changes the timbre |
| `edge_voice` | `"es-MX-DaliaNeural"` | Microsoft Edge voice for the `edge` engine |
| `rate` | `160` | espeak-ng speed in words per minute (120-220) |
| `pitch` | `48` | espeak-ng pitch (0-99) |
| `amp` | `110` | espeak-ng voice volume (0-200) |
| `format` | `12` | `12` or `24` hour format |
| `lang` | `"es"` | Language of the phrase (`es`, `en`); see [Adding a language](#adding-a-language) |
| `quiet` | unset | Do not announce within that hour range (e.g. `"23-7"`) |
| `chime` | `true` | Chime before speaking |
| `cache` | `"auto"` | Audio cache: `auto` (slow engines only), `on` or `off` |

A malformed file, an unknown key or an out-of-range value is reported as an
error (`hourly: ...`, exit code 2). `hourly --check` shows the config files in
use (in order) and the effective values.

`HOURLY_*` environment variables override the files (and the defaults) for
one-off runs, tests or systemd overrides: `HOURLY_ENGINE`, `HOURLY_PIPER_MODEL`,
`HOURLY_VOICE`, `HOURLY_EDGE_VOICE`, `HOURLY_RATE`, `HOURLY_PITCH`, `HOURLY_AMP`,
`HOURLY_FORMAT`, `HOURLY_LANG`, `HOURLY_QUIET`, `HOURLY_CHIME`, `HOURLY_CACHE`.
Booleans accept `1`/`true`/`yes`/`on` and `0`/`false`/`no`/`off`; blank
variables are ignored.

`HOURLY_CONFIG=/path/to/file.toml` replaces both file layers with that file
(handy for tests and experiments); `HOURLY_CONFIG=` (empty) disables config
files entirely and leaves defaults + `HOURLY_*`. Priority otherwise:
`HOURLY_*` > user `config.toml` > repo `config.toml` > built-in defaults.

```bash
HOURLY_ENGINE=edge HOURLY_EDGE_VOICE=es-MX-DaliaNeural ./hourly 15:45
HOURLY_FORMAT=24 ./hourly -n 18:05
```

## Options

| Option | Effect |
| --- | --- |
| `HH:MM` | Announce a concrete time (for testing) |
| `--every N` | Repeat every N minutes (15, 30 or 60) in the foreground |
| `--pregen [N]` | Pre-generate the day's clips into the cache every N minutes (15, 30 or 60; default 60) |
| `--install N` | Pre-generate clips and install a systemd timer every N minutes (15, 30 or 60) |
| `--uninstall` | Remove the systemd timer and delete the audio cache |
| `--check` | Show engine, binary/model, config file, player and cache policy |
| `--test` | Print sample phrases and exit |
| `-n, --dry-run` | Only print the phrase |
| `-V, --version` | Version |
| `-h, --help` | Help |

## How the time is said

- `15:00` → Son las tres en punto de la tarde
- `15:15` → Son las tres y cuarto de la tarde
- `15:30` → Son las tres y media de la tarde
- `15:45` → Son las cuatro menos cuarto de la tarde
- `15:20` → Son las tres y veinte de la tarde
- `15:50` → Son las cuatro menos diez de la tarde
- `1:05` → Es la una y cinco de la madrugada
- `12:00` → Son las doce en punto del mediodía
- `12:45` → Es la una menos cuarto de la tarde
- `0:00` → Son las doce en punto de la madrugada
- `18:05` with `format = 24` → Son las dieciocho y cinco

Rules: singular `Es la una`, minutes joined with `y` up to :35 and `menos`
from :36 onwards, and the part of the day based on the resulting hour
(`de la madrugada` 0-5, `de la mañana` 6-11, `del mediodía` 12,
`de la tarde` 13-19, `de la noche` 20-23). With `format = 24` no part of the
day is added.

All those strings live in `src/hourly/locales/es.toml` (Spanish) and `en.toml`
(English): number words, parts of the day and phrase templates. `phrases.py`
only decides which one to use. The audio cache includes the locale files in
its fingerprint, so editing a translation invalidates the cached clips
automatically.

```
$ HOURLY_LANG=en ./hourly -n 15:45
It's quarter to four in the afternoon
```

### Adding a language

1. Copy `src/hourly/locales/es.toml` (or `en.toml`) to
   `src/hourly/locales/<code>.toml`.
2. Translate the values, keeping the keys, the list lengths and the
   `str.format` placeholders (`{verb}`, `{hour}`, `{minutes}`, `{time}`,
   `{day_part}`). Each clock template is a whole phrase, so the fields can be
   placed in any order (compare Spanish `"{verb} {hour} y cuarto"` with
   English `"{verb} quarter past {hour}"`).
3. Announce with `lang = "<code>"` in `config.toml` or `HOURLY_LANG=<code>`.
   The language appears in `--check` and is picked up by the cache
   automatically.

The voice is independent of the language: pick a matching one with `voice`
(espeak-ng) or `edge_voice` in `config.toml` (`HOURLY_VOICE`,
`HOURLY_EDGE_VOICE`).

## Voice: Piper and espeak-ng

The default engine is `auto`: if Piper is installed *and* there is a Spanish
voice, Piper is used; otherwise `espeak-ng`. `hourly` never installs anything.

Detection order:

1. `piper_model = "PATH"` in `config.toml` (or `HOURLY_PIPER_MODEL`), used as is.
2. `piper-tts` (the name used by the AUR package) or `piper` in `PATH`; it is
   verified to actually be Piper TTS and not another app called `piper`. Then
   it looks for a Spanish `.onnx` model in `~/.local/share/piper-voices`,
   `~/.local/share/piper`, `/usr/share/piper-voices` or `/usr/share/piper`, at
   any subfolder depth (the `piper-voices-*` package stores them under
   `.../es/es_MX/<quality>/`). It prefers `es_MX`/`es-419` and `high` quality.
3. If anything is missing or Piper fails to speak, it falls back to
   `espeak-ng` without breaking.

`./hourly --check` summarises what was detected:

```
player      : pw-play
config      : /home/iax/code/hourly/config.toml
engine      : piper
binary      : /usr/bin/piper-tts
model       : /home/iax/.local/share/piper-voices/es_MX-claude-high.onnx
format      : 12h
chime       : on
language    : es
cache       : enabled (automatic: piper is slow) in /home/iax/.cache/hourly
```

To force an engine: set `engine = "espeak"`, `"piper"` or `"edge"` in
`config.toml` (or `HOURLY_ENGINE=...`).

### Edge TTS (online, optional)

`engine = "edge"` uses Microsoft Edge's Read Aloud voices through the free
[`edge-tts`](https://pypi.org/project/edge-tts/) package. It needs no account
or API key, only network access while clips are generated; playback is always
offline because the clips are cached. `auto` never picks `edge`; choose it
explicitly.

```bash
HOURLY_ENGINE=edge ./hourly 15:45          # try Edge TTS once
HOURLY_ENGINE=edge ./hourly --pregen 60    # 24 MP3 clips, ~15 s
HOURLY_ENGINE=edge ./hourly --install 60   # pre-generate and install the timer
```

Or persist it in `config.toml` (`engine = "edge"`,
`edge_voice = "es-MX-DaliaNeural"`); every run and the timer pick it up.

Other Spanish voices: `es-MX-JorgeNeural`, `es-ES-ElviraNeural`,
`es-ES-AlvaroNeural`, `es-AR-ElenaNeural`, `es-AR-TomasNeural`,
`es-CO-SalomeNeural`, `es-US-PalomaNeural`, among others.

Install the dependency (pick one; version 7.3.1 or newer is recommended
because Microsoft changed its token in October 2026):

```bash
pip install 'edge-tts>=7.3.1'     # or: uv tool install edge-tts
pip install '.[edge]'             # installs hourly together with its edge extra
```

`hourly` uses the Python module if importable, or the `edge-tts` command on
`PATH` otherwise (so `pipx`/`uv tool` installs work too). Output is MP3:
`pw-play` and `paplay` (libsndfile with MP3 support) play it directly; `aplay`
needs `ffmpeg` on `PATH` to transcode on the fly. If `edge-tts` is missing,
falls back to `espeak-ng` with a warning.

`HOURLY_ENGINE=edge ./hourly --check` shows what was detected:

```
player      : pw-play
config      : /home/iax/code/hourly/config.toml
engine      : edge (Microsoft Read Aloud)
backend     : python module
voice       : es-MX-DaliaNeural
format      : 12h
chime       : on
language    : es
cache       : enabled (automatic: edge is slow) in /home/iax/.cache/hourly
```

Note that this is Microsoft's browser endpoint, not an official API: it is
free and works well, but Microsoft could change it at any time. The local
models remain the most robust option.

### Audio cache (automatic for slow engines)

Loading Piper's model on every announcement takes 1.5-2 seconds; `espeak-ng`
takes milliseconds, and `edge` needs a network round-trip per clip. So the
cache is decided automatically from the engine:

- **espeak-ng** (fast): no cache. The clip is synthesized and played right
  away.
- **Piper and edge** (slow): cache enabled automatically. Each phrase is
  stored in `~/.cache/hourly/<interval>/HHMM.<ext>` (`.wav` for Piper and
  espeak, `.mp3` for edge) and later plays are instant. When starting
  `--every N`, the clips for the interval are pre-generated automatically
  if the cache is enabled, and `--install N` always pre-generates them
  regardless of the engine, with no need to call `--pregen` first.
- `cache = "on"` / `cache = "off"` in `config.toml` (or `HOURLY_CACHE=on|off`)
  force the behaviour.

```bash
./hourly --pregen 60             # 24 files: every hour on the hour
./hourly --pregen 30             # 48: on the hour and half past
./hourly --pregen 15             # 96: every quarter
HOURLY_ENGINE=espeak HOURLY_CACHE=on ./hourly --pregen 60   # force cache with espeak
```

With `--pregen` (or the automatic run from `--every`/`--install`) Piper is
invoked once for all phrases (`--output-dir`: loads the model once); if
espeak-ng is used or Piper lacks `--output-dir`, clips are generated one by
one. Even with the 12-hour format there are 24 files for `--pregen 60`,
because each hour includes its part of the day (`de la madrugada`,
`de la mañana`, `de la tarde`, `de la noche`, `del mediodía`).

The chime is a small deterministic WAV synthesized by `hourly` itself: it is
created on first use in `~/.cache/hourly/chime.wav` (also during `--pregen` or
`--install`, and skipped when `chime = false`), so it never needs to be
downloaded or bundled.

Each interval folder (`60`, `30`, `15`, or `on-demand` for one-off times)
stores in `.key` a fingerprint of engine, model (path, mtime and size), voice,
parameters, format and source code: if you change any of those, its WAV files
are deleted and regenerated automatically. Times that were not pre-generated
are generated on demand and cached too: `15:45` lands in `15/` and a time like
`15:47` in `on-demand/` (all folders are checked on playback). The 24 WAV
files in `60` take about 2 MB. To delete the cache:
`rm -rf ~/.cache/hourly`.

### Installing Piper (optional)

With the AUR package `piper-tts` and a separately downloaded voice:

```bash
yay -S piper-tts
/usr/bin/python -m piper_tts.download_voices es_MX-claude-high \
  --data-dir ~/.local/share/piper-voices
```

That downloads only that voice (about 61 MB) without `git-lfs` or cloning the
full 220 MB repository. Other Spanish voices: `es_MX-ald-medium`,
`es_ES-davefx-medium`, `es_ES-sharvard-medium`, `es_AR-daniela-high`.

**Note with mise**: if `python` comes from mise, `yay` will use it to build
and fail with `No module named build`. Build with the system Python:

```bash
PATH=/usr/bin:/bin yay -S piper-tts
```

## Announcing on its own

### systemd (recommended)

```bash
./hourly --install 60            # on the hour
./hourly --install 30            # also half past
./hourly --install 15            # every quarter
```

Pre-generates the clips for the interval (when the cache is active, i.e. with
Piper), creates `~/.config/systemd/user/hourly.service` and `hourly.timer`, and
enables the timer. Announcements show up in the journal
(`journalctl --user -u hourly.service`). To check it:
`systemctl --user list-timers hourly.timer`; to remove it (and delete the audio
cache): `./hourly --uninstall`. If you move the project, run `--install` again.

The timer runs `hourly` with no arguments, so it reads `config.toml` on every
tick: `quiet = "23-7"`, `format = 24`, `lang`, `engine`, etc. apply to
scheduled announcements without reinstalling. For a one-off timer override,
use `HOURLY_*` (e.g. in the systemd unit).

To run even without an open session: `loginctl enable-linger $USER`.

### cron

```
0 * * * * /path/to/hourly/hourly     # quiet hours and format come from config.toml
```

## Architecture

```
hourly                   executable launcher (adds src/ to the path)
config.toml              baseline preferences for running from the checkout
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

### Adding an engine

An engine only needs to know how to turn text into a WAV file. To add one:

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

## Tests

```bash
python3 -m unittest discover -s tests
```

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

```bash
./hourly --uninstall
rm -f ~/.cache/yay/piper-tts/*.pkg.tar.zst   # only if you built the AUR package
```
