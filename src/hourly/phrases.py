"""How the time is said, with the wording loaded from locale files.

The strings live in ``locales/<code>.toml``; this module only holds the logic
that puts them together. To add a language, copy ``locales/es.toml`` (or
``locales/en.toml``) to ``locales/<code>.toml``, translate the values (keeping
the keys) and select it with ``lang = "<code>"`` in ``config.toml`` or
``HOURLY_LANG=<code>``.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from functools import lru_cache
from importlib import resources
from typing import Any, Mapping

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10
    import tomli as tomllib

DEFAULT_LANGUAGE = "es"

_LOCALES_DIR = "locales"


@dataclass(frozen=True, slots=True)
class DayPart:
    """A range of hours (start inclusive, end exclusive) and how it is named."""

    start: int
    end: int
    name: str


@dataclass(frozen=True, slots=True)
class Clock12:
    """Wording of the 12-hour clock. Each template is a whole time phrase and
    may place ``{verb}``, ``{hour}`` and ``{minutes}`` in any order."""

    verb_one: str
    verb_many: str
    on_the_hour: str
    quarter_past: str
    half_past: str
    minutes_past: str
    quarter_to: str
    minutes_to: str
    sentence: str


@dataclass(frozen=True, slots=True)
class Clock24:
    """Wording of the 24-hour clock."""

    verb_one: str
    verb_many: str
    on_the_hour: str
    minutes_past: str
    zero: str
    zero_minutes: str


@dataclass(frozen=True, slots=True)
class Locale:
    """Everything needed to say a time in one language."""

    language: str
    units: tuple[str, ...]
    tens: tuple[str, ...]
    joiner: str
    hour_forms: dict[int, str]
    day_parts: tuple[DayPart, ...]
    clock12: Clock12
    clock24: Clock24

    def number(self, n: int, *, hours: bool = False) -> str:
        """Number from 0 to 59; ``hours`` picks the form used for hours."""
        if not 0 <= n <= 59:
            raise ValueError(f"number out of range: {n} (0-59)")
        if hours and n in self.hour_forms:
            return self.hour_forms[n]
        if n < len(self.units):
            return self.units[n]
        tens, units = divmod(n, 10)
        if units == 0:
            return self.tens[tens]
        word = self.hour_forms.get(units, self.units[units]) if hours else self.units[units]
        return f"{self.tens[tens]}{self.joiner}{word}"

    def part_of_day(self, hour24: int) -> str:
        """Name of the part of the day the given hour (0-23) belongs to."""
        for part in self.day_parts:
            if part.start <= hour24 < part.end:
                return part.name
        raise ValueError(f"no part of the day defined for hour {hour24}")

    def phrase(self, hour24: int, minute: int, fmt: int = 12) -> str:
        """Phrase announcing the given time, in 12- or 24-hour format."""
        if not 0 <= hour24 <= 23:
            raise ValueError(f"hour out of range: {hour24} (0-23)")
        if not 0 <= minute <= 59:
            raise ValueError(f"minute out of range: {minute} (0-59)")
        if fmt == 24:
            return self._phrase24(hour24, minute)
        if fmt == 12:
            return self._phrase12(hour24, minute)
        raise ValueError(f"invalid format: {fmt!r} (use 12 or 24)")

    def _phrase12(self, hour24: int, minute: int) -> str:
        clock = self.clock12
        following = (hour24 + 1) % 24
        target = hour24
        minutes: int | None = None

        if minute == 0:
            template = clock.on_the_hour
        elif minute == 15:
            template = clock.quarter_past
        elif minute == 30:
            template = clock.half_past
        elif minute <= 35:
            template = clock.minutes_past
            minutes = minute
        elif minute == 45:
            template = clock.quarter_to
            target = following
        else:
            template = clock.minutes_to
            minutes = 60 - minute
            target = following

        display = target % 12 or 12
        time = template.format(
            verb=clock.verb_one if display == 1 else clock.verb_many,
            hour=self.number(display, hours=True),
            minutes="" if minutes is None else self.number(minutes),
        )
        return clock.sentence.format(time=time, day_part=self.part_of_day(target))

    def _phrase24(self, hour24: int, minute: int) -> str:
        clock = self.clock24
        if hour24 == 0:
            if minute == 0:
                return clock.zero
            return clock.zero_minutes.format(
                zero=clock.zero, minutes=self.number(minute)
            )

        template = clock.on_the_hour if minute == 0 else clock.minutes_past
        return template.format(
            verb=clock.verb_one if hour24 == 1 else clock.verb_many,
            hour=self.number(hour24, hours=True),
            minutes=self.number(minute),
        )


def _table(data: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    try:
        table = data[name]
    except KeyError:
        raise ValueError(f"locale is missing the [{name}] section") from None
    if not isinstance(table, Mapping):
        raise ValueError(f"[{name}] must be a table")
    return table


def _build(cls, table: Mapping[str, Any], section: str):
    """Instantiate a dataclass from a TOML table, rejecting unknown keys."""
    known = {field.name for field in fields(cls)}
    missing = known - table.keys()
    if missing:
        raise ValueError(f"[{section}] is missing: {', '.join(sorted(missing))}")
    unknown = table.keys() - known
    if unknown:
        raise ValueError(f"[{section}] has unknown keys: {', '.join(sorted(unknown))}")
    return cls(**{name: table[name] for name in known})


def _parse(language: str, data: Mapping[str, Any]) -> Locale:
    numbers = _table(data, "numbers")
    for key in ("units", "tens"):
        if key not in numbers:
            raise ValueError(f"[numbers] is missing: {key}")
    locale = Locale(
        language=str(data.get("language", language)),
        units=tuple(numbers["units"]),
        tens=tuple(numbers["tens"]),
        joiner=str(numbers.get("joiner", " ")),
        hour_forms={int(key): value for key, value in numbers.get("hour_forms", {}).items()},
        day_parts=tuple(
            DayPart(start=int(part["start"]), end=int(part["end"]), name=str(part["name"]))
            for part in data.get("day_parts", ())
        ),
        clock12=_build(Clock12, _table(data, "clock12"), "clock12"),
        clock24=_build(Clock24, _table(data, "clock24"), "clock24"),
    )
    _validate(locale)
    return locale


def _validate(locale: Locale) -> None:
    if len(locale.units) < 30:
        raise ValueError("locale: [numbers].units needs 30 entries (0-29)")
    if len(locale.tens) < 6:
        raise ValueError("locale: [numbers].tens needs 6 entries (index 0-5)")
    for hour in range(24):
        locale.part_of_day(hour)  # raises ValueError if a range is missing


def available_languages() -> tuple[str, ...]:
    """Codes of the locale files shipped with hourly."""
    directory = resources.files(__package__).joinpath(_LOCALES_DIR)
    return tuple(
        sorted(entry.name.removesuffix(".toml") for entry in directory.iterdir()
               if entry.name.endswith(".toml"))
    )


@lru_cache(maxsize=None)
def load(language: str = DEFAULT_LANGUAGE) -> Locale:
    """Load (and cache) the locale file for ``language``."""
    path = resources.files(__package__).joinpath(_LOCALES_DIR, f"{language}.toml")
    try:
        raw = path.read_text(encoding="utf-8")
    except (FileNotFoundError, ModuleNotFoundError):
        available = ", ".join(available_languages()) or "none"
        raise ValueError(
            f"unknown language: {language!r} (available: {available})"
        ) from None
    return _parse(language, tomllib.loads(raw))


def phrase_for(
    hour24: int,
    minute: int,
    fmt: int = 12,
    *,
    language: str = DEFAULT_LANGUAGE,
) -> str:
    """Phrase announcing the given time, in 12- or 24-hour format."""
    return load(language).phrase(hour24, minute, fmt)
