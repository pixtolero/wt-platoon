import ast
import string
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import translations as t  # noqa: E402

try:
    from tests.test_logic import load_app
    import bs4  # noqa: F401
    import requests  # noqa: F401
except ImportError:  # requests / beautifulsoup4 missing: app-level tests skip
    load_app = None

TRANSLATED = [code for code in t.LANGUAGES if code != "en"]


def fields(text: str) -> set:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def used_msgids() -> set:
    """Every literal passed to tr() / N_() in the application."""
    tree = ast.parse((ROOT / "wt-platoon.py").read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("tr", "N_")
                and node.args and isinstance(node.args[0], ast.Constant)):
            found.add(node.args[0].value)
    return found


class CatalogTests(unittest.TestCase):
    def tearDown(self):
        t.set_language("en")

    def test_every_language_has_the_same_texts(self):
        reference = set(t.CATALOG["fr"])
        for code in TRANSLATED:
            with self.subTest(language=code):
                self.assertEqual(set(t.CATALOG[code]), reference)

    def test_every_text_used_by_the_app_is_translated(self):
        missing = used_msgids() - set(t.CATALOG["fr"])
        self.assertEqual(missing, set())

    def test_no_unused_texts(self):
        ranks = {"Commander", "Deputy", "Officer", "Sergeant", "Private"}  # via rank_label()
        self.assertEqual(set(t.CATALOG["fr"]) - used_msgids() - ranks, set())

    def test_placeholders_match_the_english_text(self):
        for code in TRANSLATED:
            for msgid, text in t.CATALOG[code].items():
                with self.subTest(language=code, msgid=msgid[:40]):
                    self.assertTrue(text.strip())
                    self.assertEqual(fields(text), fields(msgid))

    def test_months(self):
        for code in t.LANGUAGES:
            self.assertEqual(len(t.MONTHS[code]), 12)
            self.assertEqual(len(t.MONTHS_ABBR[code]), 12)

    def test_fallback_to_english(self):
        t.set_language("fr")
        self.assertEqual(t.tr("Refresh"), "Actualiser")
        self.assertEqual(t.tr("Not in the catalog"), "Not in the catalog")
        self.assertEqual(t.tr("Filter by {rank}", rank="X"), "Filtrer : X")
        t.set_language("en")
        self.assertEqual(t.tr("Refresh"), "Refresh")

    def test_language_detection(self):
        detect = t.detect_language
        self.assertEqual(detect({"LANG": "fr_FR.UTF-8"}), "fr")
        self.assertEqual(detect({"LANG": "ru_RU.UTF-8"}), "ru")
        self.assertEqual(detect({"LANG": "de_DE@euro"}), "de")
        self.assertEqual(detect({"LANGUAGE": "pt_BR:es:en", "LANG": "fr_FR"}), "es")
        self.assertEqual(detect({"LC_ALL": "C", "LANG": "it_IT.UTF-8"}), "it")
        self.assertEqual(detect({"LANG": "ja_JP.UTF-8"}), "en")
        self.assertEqual(detect({}), "en")

    def test_set_language(self):
        self.assertEqual(t.set_language("de"), "de")
        self.assertEqual(t.set_language("xx"), t.detect_language())  # unknown code
        self.assertEqual(t.set_language("auto"), t.detect_language())


@unittest.skipIf(load_app is None, "requests / beautifulsoup4 not installed")
class AppInLanguagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = load_app()

    def tearDown(self):
        t.set_language("en")

    def test_dates_follow_the_language(self):
        import datetime as dt
        day = dt.date(2026, 12, 3)
        expected = {"en": "03 December 2026", "fr": "03 décembre 2026",
                    "es": "03 diciembre 2026", "it": "03 dicembre 2026",
                    "de": "03 Dezember 2026", "ru": "03 декабря 2026"}
        for code, text in expected.items():
            t.set_language(code)
            self.assertEqual(self.app.fmt_day(day), text)
        t.set_language("fr")
        self.assertEqual(self.app.fmt_day_month_abbr(day), "03 déc.")

    def test_ranks_are_translated_and_unknown_ranks_kept(self):
        t.set_language("de")
        self.assertEqual(self.app.rank_label("Commander"), "Kommandant")
        self.assertEqual(self.app.rank_label("Founder"), "Founder")

    def test_discord_message_is_translated_without_names(self):
        data = {"name": "X", "tag": "T", "members_count": 2,
                "fetched_at": "2026-12-03T10:00:00+00:00",
                "members": [{"name": "Alice", "activity": 0, "personal_rating": 0,
                             "rank": "Commander", "joined": "01.01.2025"},
                            {"name": "Bob", "activity": 10, "personal_rating": 0,
                             "rank": "Private", "joined": "01.01.2025"}]}
        t.set_language("ru")
        payload = self.app.build_discord_payload(data)
        names = [f["name"] for f in payload["embeds"][0]["fields"]]
        self.assertIn("Участники", names)
        self.assertIn("Командир: 1", str(payload))
        self.assertNotIn("Alice", str(payload))

    def test_chart_texts_in_every_language(self):
        fake = SimpleNamespace(data={"members": [{"activity": a} for a in (0, 5, 3960)]})
        for code in t.LANGUAGES:
            t.set_language(code)
            texts = []
            cr = MagicMock()
            cr.text_extents.return_value = (0, 0, 20, 8)
            cr.show_text.side_effect = texts.append
            self.app.MainWindow._draw_histogram_inner(fake, cr, 800, 260)
            self.assertIn(t.tr(
                "distribution of activity: none, then steps of {step} up to {max}",
                step="396", max="3,960"), texts)


if __name__ == "__main__":
    unittest.main()
