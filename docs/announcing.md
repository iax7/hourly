# Announcing on its own

## systemd (recommended)

```sh
./hourly --install 60            # on the hour
./hourly --install 30            # also half past
./hourly --install 15            # every quarter
```

Pre-generates the clips for the interval, creates
`~/.config/systemd/user/hourly.service` and `hourly.timer`, and enables the
timer. Announcements show up in the journal:

```sh
journalctl --user -u hourly.service
systemctl --user list-timers hourly.timer
```

Remove the timer and delete the audio cache with `./hourly --uninstall`. If
you move the project, run `--install` again.

The timer runs `hourly` with no arguments, so it reads `config.toml` on every
tick: `quiet = "23-7"`, `format = 24`, `lang`, `engine`, etc. apply to
scheduled announcements without reinstalling. For a one-off timer override,
use `HOURLY_*` (e.g. in the systemd unit).

To run even without an open session: `loginctl enable-linger $USER`.

## Foreground loop

```sh
./hourly --every 60     # keeps running in the terminal, every 15, 30 or 60 minutes
```

When starting `--every N`, the clips for the interval are pre-generated
automatically if the cache is enabled.

## cron

```cron
0 * * * * /path/to/hourly/hourly     # quiet hours and format come from config.toml
```

## Pre-generating clips

```sh
./hourly --pregen 60             # 24 files: every hour on the hour
./hourly --pregen 30             # 48: on the hour and half past
./hourly --pregen 15             # 96: every quarter
HOURLY_ENGINE=espeak HOURLY_CACHE=on ./hourly --pregen 60   # force cache with espeak
```

`--install N` always pre-generates clips, regardless of the engine. See
[configuration](configuration.md#audio-cache) for cache details.
