<h1 align="center">hourly</h1>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-08C?style=flat" alt="License: MIT" />
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat&amp;logo=python&amp;logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/dependencies-none-08C?style=flat" alt="No dependencies" />
  <img src="https://img.shields.io/badge/voice-Edge%20TTS%20%7C%20Piper%20%7C%20espeak-5A0FC8?style=flat" alt="Voice engines: Edge TTS, Piper, espeak" />
  <img src="https://img.shields.io/badge/timer-systemd-2496ED?style=flat&amp;logo=systemd&amp;logoColor=white" alt="systemd timer" />
</p>

<h2 align="center">Announce the time out loud, macOS style.</h2>

<p align="center">
  A soft chime followed by the time spoken in natural Spanish. One command,
  cached clips, and a systemd timer if you want it to run on its own.
</p>

<p align="center">
  <img src="docs/macos-announce-the-time.webp" alt="macOS Clock settings with Announce the time enabled" width="480" />
</p>

<h3 align="center"><a href="#getting-started"><ins>Get started</ins></a> &nbsp;·&nbsp; <a href="#edge-tts-natural-voice"><ins>Natural voice with Edge TTS →</ins></a> &nbsp;·&nbsp; <a href="docs/engines.md"><ins>All voices →</ins></a></h3>

## Features

<table>
<tr>
<td width="50%" valign="middle">

### A voice that sounds natural

Use Microsoft's free neural voices through Edge TTS — `es-MX-DaliaNeural`
sounds close to Siri. No account, no API key, clips are cached for offline
playback.

[Set up Edge TTS →](#edge-tts-natural-voice)

</td>
<td width="50%" valign="middle">

### Or fully offline

Piper gives a neural voice from a single local `.onnx` model, and `espeak-ng`
is the zero-setup fallback. Pick whichever is installed with one config key.

[Voices and engines →](docs/engines.md)

</td>
</tr>
<tr>
<td width="50%" valign="middle">

### Says the time like a person

"Son las cuatro menos cuarto de la tarde", "Es la una y cinco de la
madrugada". Spanish and English wording live in plain TOML locale files.

[How the time is said →](docs/languages.md)

</td>
<td width="50%" valign="middle">

### Runs on its own

Pre-generate the day's clips and install a user systemd timer for every 15,
30 or 60 minutes. Quiet hours keep it silent at night.

[Announcing on its own →](docs/announcing.md)

</td>
</tr>
</table>

**Also in the box:**

- **Automatic cache**: slow engines (Edge, Piper) generate each phrase once and replay instantly; any config change invalidates it.
- **Live config**: edit `config.toml` and the next tick picks it up, no reinstall needed.
- **Chime included**: a small synthesized WAV, no asset to download.
- **Pure Python**: standard library only (plus optional `edge-tts`); playback via PipeWire, PulseAudio or ALSA.

---

## Requirements

- `python3` >= 3.10.
- A player: `pw-play` (PipeWire), `paplay` (PulseAudio) or `aplay` (ALSA).
- A speech engine: `espeak-ng` at minimum, or Piper with a Spanish model, or `edge-tts` for natural online voices.
- Optional: `ffmpeg` only if you play Edge MP3 clips through `aplay`; `pw-play`/`paplay` play them directly.
- Optional: user `systemd` for scheduled announcements.

## Getting started

```sh
./hourly             # announce the current time
./hourly 15:45       # announce a concrete time (for testing)
./hourly --test      # show how several times would be said
./hourly -n          # print the phrase without speaking
./hourly --check     # engine, voice, player, config file and cache in use
```

Preferences live in `config.toml`, not in CLI flags. Running from a clone
(`./hourly` or `python -m hourly`) reads the checked-in `config.toml`; an
installed copy uses `~/.config/hourly/config.toml` instead. Both are overridden
by `HOURLY_*` environment variables. See [configuration](docs/configuration.md).

## Edge TTS (natural voice)

```sh
uv tool install edge-tts        # or: pip install 'edge-tts>=7.3.1'
```

Set in `config.toml`:

```toml
engine = "edge"
edge_voice = "es-MX-DaliaNeural"
```

Then:

```sh
./hourly --check         # backend and voice detected
./hourly 15:45           # test one announcement
./hourly --pregen 60     # 24 MP3 clips for the day
./hourly --install 60    # pre-generate and install the systemd timer
```

`uv tool` installs to `~/.local/bin`, which must be on `PATH`. No account or
API key; network is only needed while generating clips. Other Spanish voices:
`es-MX-JorgeNeural`, `es-US-PalomaNeural`, `es-CO-SalomeNeural`. Details and
caveats: [Edge TTS](docs/engines.md#edge-tts-natural-voice-online).

## Docs

- [Engines](docs/engines.md): Edge TTS, Piper and espeak-ng setup and voices.
- [Configuration](docs/configuration.md): config keys, env vars and the audio cache.
- [Languages](docs/languages.md): how the time is said and how to add a language.
- [Announcing on its own](docs/announcing.md): systemd timer, cron and pre-generation.
- [Development](docs/development.md): tests, architecture, adding an engine, uninstall.

---

<p align="center">
  <sub>hourly is open source under the <a href="LICENSE">MIT License</a>. Built to say the time out loud.</sub>
</p>
