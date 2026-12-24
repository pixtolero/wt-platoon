import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

try:
    import bs4
    import requests
    from tests.test_logic import load_app
except ImportError:
    load_app = None

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@unittest.skipIf(load_app is None, "requests / beautifulsoup4 not installed")
class FixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = load_app()

    def setUp(self):
        self.app.set_language("en")

    def fixture(self, relative):
        return (FIXTURES / relative).read_text(encoding="utf-8")

    def expected(self, relative):
        return json.loads(self.fixture(relative))

    def soup(self, relative):
        return bs4.BeautifulSoup(self.fixture(relative), "html.parser")

    def response(self, relative):
        content = self.fixture(relative).encode("utf-8")
        return MagicMock(content=content, text=content.decode("utf-8"), status_code=200)

    def assert_squadron(self, data, expected):
        for key in ("tag", "name", "members_count", "description", "members"):
            self.assertEqual(data[key], expected[key])

    def test_table_fixture(self):
        expected = self.expected("squadron/expected.json")
        members = self.app._parse_table(self.soup("squadron/table.html"))
        self.assertEqual(members, expected["members"])

    def test_fallback_fixture(self):
        expected = self.expected("squadron/expected.json")
        soup = self.soup("squadron/fallback.html")
        self.assertEqual(self.app._parse_table(soup), [])
        self.assertEqual(self.app._parse_text(soup), expected["members"])

    def test_description_fixture(self):
        description = self.app._parse_description(self.soup("squadron/description.html"))
        self.assertEqual(description, "We play SQB.\nMic required.")

    def test_fetch_squadron_fixtures(self):
        expected = self.expected("squadron/expected.json")
        for name in ("table.html", "fallback.html"):
            with self.subTest(fixture=name):
                relative = f"squadron/{name}"
                with patch.object(self.app.requests, "get", return_value=self.response(relative)):
                    data = self.app.fetch_squadron("ABC")
                self.assert_squadron(data, expected)

    def test_incomplete_fixture_keeps_valid_members(self):
        relative = "squadron/incomplete.html"
        with patch.object(self.app.requests, "get", return_value=self.response(relative)):
            data = self.app.fetch_squadron("ABC")
        self.assertEqual(data["members_count"], 3)
        self.assertEqual([member["name"] for member in data["members"]], ["Alice", "Bob"])

    def test_unexpected_markup_saves_debug_page(self):
        relative = "squadron/unexpected.html"
        with tempfile.TemporaryDirectory() as tmp:
            debug = Path(tmp) / "last_fetch.html"
            with patch.object(self.app.requests, "get", return_value=self.response(relative)), \
                    patch.object(self.app, "DEBUG_HTML", debug):
                with self.assertRaises(ValueError):
                    self.app.fetch_squadron("ABC")
            self.assertEqual(debug.read_text(encoding="utf-8"), self.fixture(relative))

    def test_season_rss_fixture(self):
        expected = self.expected("season/expected.json")
        with patch.object(self.app, "_resolve_season_feed_url", return_value=expected["source_url"]), \
                patch.object(self.app.requests, "get", return_value=self.response("season/schedule.rss")):
            schedule = self.app.fetch_forum_schedule()
        schedule.pop("fetched_at")
        schedule["season_start"] = schedule["season_start"].isoformat()
        schedule["season_end"] = schedule["season_end"].isoformat()
        for week in schedule["weeks"]:
            week["start"] = week["start"].isoformat()
            week["end"] = week["end"].isoformat()
        self.assertEqual(schedule, expected)


if __name__ == "__main__":
    unittest.main()
