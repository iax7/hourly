# Voices and engines

`engine` accepts `auto` (default: Piper if installed with a Spanish voice,
otherwise espeak-ng — never Edge), `piper`, `espeak` or `edge`. `hourly`
never installs anything by itself.

## Edge TTS (natural voice, online)

`engine = "edge"` uses Microsoft's free Read Aloud voices through the
[`edge-tts`](https://pypi.org/project/edge-tts/) package. No account or API
key; the network is only needed while generating clips, playback is offline
from the cache.

### Install

```sh
uv tool install edge-tts
# or: pip install 'edge-tts>=7.3.1'
# or: pip install '.[edge]'        # hourly together with its edge extra
```

`uv tool` puts `edge-tts` in `~/.local/bin`, which must be on `PATH`.
`hourly` uses the Python module if importable, otherwise the `edge-tts`
command on `PATH`. Version 7.3.1 or newer is recommended (Microsoft changed
its token in October 2026).

### Configure and use

Set in `config.toml`:

```toml
engine = "edge"
edge_voice = "es-MX-DaliaNeural"
```

Then:

```sh
./hourly --check         # backend and voice detected
./hourly 15:45           # test one announcement
./hourly --pregen 60     # 24 MP3 clips for the day, ~15 s
./hourly --install 60    # pre-generate and install the systemd timer
```

One-off without editing the config:

```sh
HOURLY_ENGINE=edge HOURLY_EDGE_VOICE=es-MX-DaliaNeural ./hourly 15:45
```

Other Spanish voices: `es-MX-JorgeNeural`, `es-US-PalomaNeural`,
`es-CO-SalomeNeural`, `es-PE-CamilaNeural`, `es-AR-ElenaNeural`,
`es-ES-ElviraNeural`, `es-ES-AlvaroNeural`. Change `edge_voice`, then run
`./hourly --pregen 60` to regenerate the cache.

Output is MP3: `pw-play` and `paplay` (libsndfile with MP3 support) play it
directly; `aplay` needs `ffmpeg` on `PATH` to transcode on the fly. If
`edge-tts` is missing, `hourly` falls back to `espeak-ng` with a warning.
If Edge synthesis fails (for example right after resuming from sleep, before
Wi-Fi reconnects), it falls back immediately to Piper when a voice is
installed, and then to `espeak-ng`.

`./hourly --check` shows what was detected:

```
player      : pw-play
config      : /home/iax/code/hourly/config.toml
engine      : edge (Microsoft Read Aloud)
backend     : cli: /home/iax/.local/bin/edge-tts
voice       : es-MX-DaliaNeural
format      : 12h
chime       : on
language    : es
cache       : enabled (automatic: edge is slow) in /home/iax/.cache/hourly
```

This is Microsoft's browser endpoint, not an official API: it is free and
works well, but Microsoft could change it at any time. The local engines
remain the most robust option.

## Piper (offline, optional)

```sh
yay -S piper-tts
/usr/bin/python -m piper_tts.download_voices es_MX-claude-high \
  --data-dir ~/.local/share/piper-voices
```

That downloads only one voice (~61 MB) without `git-lfs` or cloning the full
repository. Other Spanish voices: `es_MX-ald-medium`, `es_ES-davefx-medium`,
`es_ES-sharvard-medium`, `es_AR-daniela-high`.

Set `piper_model = "/path/to/voice.onnx"` to force a model; otherwise
`hourly` searches `~/.local/share/piper-voices`, `~/.local/share/piper`,
`/usr/share/piper-voices` and `/usr/share/piper` at any subfolder depth
(the `piper-voices-*` package stores them under `.../es/es_MX/<quality>/`).
It prefers `es_MX`/`es-419` and `high` quality. It looks for `piper-tts`
(the AUR package name) or `piper` in `PATH`, and verifies the binary is
really Piper TTS.

**Note with mise**: if `python` comes from mise, `yay` may fail with
`No module named build`. Build with the system Python:

```sh
PATH=/usr/bin:/bin yay -S piper-tts
```

## espeak-ng (offline, minimum)

Tweak `voice` (`es-419+f3`, `es`, `+m3` changes timbre), `rate` (120–220
wpm), `pitch` (0–99) and `amp` (0–200) in `config.toml`. This is the last
fallback if Piper or Edge fails.
