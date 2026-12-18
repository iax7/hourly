import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hourly.phrases import (
    DEFAULT_LANGUAGE,
    available_languages,
    load,
    phrase_for,
)


class TestNumbers(unittest.TestCase):
    def setUp(self):
        self.locale = load(DEFAULT_LANGUAGE)

    def test_basic(self):
        self.assertEqual(self.locale.number(0), "cero")
        self.assertEqual(self.locale.number(15), "quince")
        self.assertEqual(self.locale.number(21), "veintiuno")
        self.assertEqual(self.locale.number(29), "veintinueve")
        self.assertEqual(self.locale.number(30), "treinta")
        self.assertEqual(self.locale.number(41), "cuarenta y uno")
        self.assertEqual(self.locale.number(59), "cincuenta y nueve")

    def test_hour_forms(self):
        self.assertEqual(self.locale.number(1, hours=True), "una")
        self.assertEqual(self.locale.number(21, hours=True), "veintiuna")
        self.assertEqual(self.locale.number(31, hours=True), "treinta y una")
        self.assertEqual(self.locale.number(2, hours=True), "dos")

    def test_out_of_range(self):
        with self.assertRaises(ValueError):
            self.locale.number(60)


class TestPhrases12h(unittest.TestCase):
    CASES = {
        (15, 0): "Son las tres en punto de la tarde",
        (15, 15): "Son las tres y cuarto de la tarde",
        (15, 30): "Son las tres y media de la tarde",
        (15, 45): "Son las cuatro menos cuarto de la tarde",
        (15, 20): "Son las tres y veinte de la tarde",
        (15, 50): "Son las cuatro menos diez de la tarde",
        (3, 0): "Son las tres en punto de la madrugada",
        (1, 5): "Es la una y cinco de la madrugada",
        (12, 0): "Son las doce en punto del mediodía",
        (12, 45): "Es la una menos cuarto de la tarde",
        (0, 0): "Son las doce en punto de la madrugada",
        (0, 35): "Son las doce y treinta y cinco de la madrugada",
        (0, 36): "Es la una menos veinticuatro de la madrugada",
        (6, 0): "Son las seis en punto de la mañana",
        (11, 59): "Son las doce menos uno del mediodía",
        (13, 0): "Es la una en punto de la tarde",
        (20, 30): "Son las ocho y media de la noche",
        (23, 45): "Son las doce menos cuarto de la madrugada",
    }

    def test_cases(self):
        for (hour, minute), expected in self.CASES.items():
            with self.subTest(hour=hour, minute=minute):
                self.assertEqual(phrase_for(hour, minute), expected)

    def test_part_of_day(self):
        locale = load(DEFAULT_LANGUAGE)
        self.assertEqual(locale.part_of_day(0), "de la madrugada")
        self.assertEqual(locale.part_of_day(5), "de la madrugada")
        self.assertEqual(locale.part_of_day(6), "de la mañana")
        self.assertEqual(locale.part_of_day(11), "de la mañana")
        self.assertEqual(locale.part_of_day(12), "del mediodía")
        self.assertEqual(locale.part_of_day(13), "de la tarde")
        self.assertEqual(locale.part_of_day(19), "de la tarde")
        self.assertEqual(locale.part_of_day(20), "de la noche")
        self.assertEqual(locale.part_of_day(23), "de la noche")


class TestPhrases24h(unittest.TestCase):
    def test_cases(self):
        self.assertEqual(phrase_for(0, 0, 24), "Son las cero horas")
        self.assertEqual(phrase_for(0, 5, 24), "Son las cero horas y cinco")
        self.assertEqual(phrase_for(1, 0, 24), "Es la una en punto")
        self.assertEqual(phrase_for(1, 21, 24), "Es la una y veintiuno")
        self.assertEqual(phrase_for(18, 5, 24), "Son las dieciocho y cinco")
        self.assertEqual(phrase_for(21, 0, 24), "Son las veintiuna en punto")
        self.assertEqual(phrase_for(23, 45, 24), "Son las veintitrés y cuarenta y cinco")


class TestEnglish(unittest.TestCase):
    CASES_12H = {
        (15, 0): "It's three o'clock in the afternoon",
        (15, 15): "It's quarter past three in the afternoon",
        (15, 30): "It's half past three in the afternoon",
        (15, 45): "It's quarter to four in the afternoon",
        (15, 20): "It's twenty past three in the afternoon",
        (15, 50): "It's ten to four in the afternoon",
        (0, 0): "It's twelve o'clock at night",
        (1, 5): "It's five past one at night",
        (12, 0): "It's twelve o'clock at noon",
        (12, 45): "It's quarter to one in the afternoon",
        (6, 0): "It's six o'clock in the morning",
        (18, 0): "It's six o'clock in the evening",
        (20, 30): "It's half past eight at night",
        (23, 45): "It's quarter to twelve at night",
    }

    def test_numbers(self):
        locale = load("en")
        self.assertEqual(locale.number(0), "zero")
        self.assertEqual(locale.number(21), "twenty-one")
        self.assertEqual(locale.number(41), "forty-one")
        self.assertEqual(locale.number(59), "fifty-nine")
        self.assertEqual(locale.number(1, hours=True), "one")

    def test_12h(self):
        for (hour, minute), expected in self.CASES_12H.items():
            with self.subTest(hour=hour, minute=minute):
                self.assertEqual(phrase_for(hour, minute, language="en"), expected)

    def test_24h(self):
        cases = {
            (0, 0): "It's midnight",
            (0, 5): "It's five past midnight",
            (1, 0): "It's one o'clock",
            (1, 21): "It's one twenty-one",
            (18, 5): "It's eighteen five",
            (23, 45): "It's twenty-three forty-five",
        }
        for (hour, minute), expected in cases.items():
            with self.subTest(hour=hour, minute=minute):
                self.assertEqual(
                    phrase_for(hour, minute, 24, language="en"), expected
                )


class TestLocales(unittest.TestCase):
    def test_default_is_available(self):
        self.assertIn(DEFAULT_LANGUAGE, available_languages())

    def test_shipped_languages(self):
        self.assertEqual(available_languages(), ("en", "es"))

    def test_every_shipped_locale_loads(self):
        for language in available_languages():
            with self.subTest(language=language):
                locale = load(language)
                self.assertEqual(locale.language, language)
                for hour in range(24):
                    self.assertTrue(locale.part_of_day(hour))

    def test_explicit_language(self):
        self.assertEqual(
            phrase_for(15, 45, language=DEFAULT_LANGUAGE),
            "Son las cuatro menos cuarto de la tarde",
        )

    def test_unknown_language(self):
        with self.assertRaises(ValueError) as caught:
            load("xx")
        self.assertIn("unknown language", str(caught.exception))
        self.assertIn(DEFAULT_LANGUAGE, str(caught.exception))

    def test_invalid_format(self):
        with self.assertRaises(ValueError):
            phrase_for(15, 0, 11)


if __name__ == "__main__":
    unittest.main()
