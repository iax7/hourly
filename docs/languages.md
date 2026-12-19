# How the time is said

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
(`de la madrugada` 0–5, `de la mañana` 6–11, `del mediodía` 12, `de la tarde`
13–19, `de la noche` 20–23). With `format = 24` no part of the day is added.

All those strings live in `src/hourly/locales/es.toml` (Spanish) and `en.toml`
(English): number words, parts of the day and phrase templates. `phrases.py`
only decides which one to use. The audio cache includes the locale files in
its fingerprint, so editing a translation invalidates cached clips
automatically.

```
$ HOURLY_LANG=en ./hourly -n 15:45
It's quarter to four in the afternoon
```

## Adding a language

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
