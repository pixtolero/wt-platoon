import datetime as dt
import unittest
from unittest.mock import MagicMock, patch

import wtvector
from tests.test_logic import load_app, member


class WTVectorParsingTests(unittest.TestCase):
    def test_clan_tags_are_normalized_and_matched(self):
        clans = [{"id": "1", "clan": "OTHER"}, {"id": "2", "clan": "[=REIZ=]"}]
        self.assertEqual(wtvector.normalize_tag(" [reiz] "), "reiz")
        self.assertIs(wtvector.find_clan(clans, "REIZ"), clans[1])
        self.assertIsNone(wtvector.find_clan(clans, ""))

    def test_schedule_uses_one_based_weeks_and_keeps_sessions(self):
        payload = {
            "season": "2026-S6",
            "currentWeek": 1,
            "weeks": [
                {"week": 0, "br": 14.7,
                 "startsAt": "2026-11-01T18:00:00+00:00",
                 "endsAt": "2026-11-08T18:00:00+00:00"},
                {"week": 1, "br": 12,
                 "startsAt": "2026-11-08T18:00:00+00:00",
                 "endsAt": "2026-11-15T18:00:00+00:00"},
            ],
            "sessions": [{"region": "EU",
                          "startsAt": "2026-11-08T18:00:00+00:00",
                          "endsAt": "2026-11-08T20:00:00+00:00"}],
        }
        schedule = wtvector.parse_schedule(payload, "2026-11-01T10:00:00+00:00")
        self.assertEqual([week["num"] for week in schedule["weeks"]], [1, 2])
        self.assertEqual(schedule["current_week"], 2)
        self.assertEqual(schedule["source"], "wtvector")
        self.assertEqual(schedule["weeks"][0]["starts_at"],
                         "2026-11-01T18:00:00+00:00")
        self.assertEqual(schedule["sessions"], payload["sessions"])
        with self.assertRaises(wtvector.WTVectorError):
            wtvector.parse_schedule({})
        with self.assertRaises(wtvector.WTVectorError):
            wtvector.parse_schedule({**payload, "sessions": {}})

    def test_record_boards_are_limited_and_validated(self):
        rows = [{"id": str(index), "name": f"Player {index}",
                 "battles": index, "value": index + 0.5} for index in range(6)]
        boards = wtvector.record_boards(
            {"boards": {"rating": rows, "winRate": "invalid", "kd": rows[:1]}},
            limit=2,
        )
        self.assertEqual([board["key"] for board in boards], ["rating", "kd"])
        self.assertEqual(len(boards[0]["entries"]), 2)
        self.assertEqual(boards[0]["entries"][0]["name"], "Player 0")
        with self.assertRaises(wtvector.WTVectorError):
            wtvector.record_boards({})


class WTVectorClientTests(unittest.TestCase):
    def test_json_is_cached(self):
        response = MagicMock(status_code=200)
        response.json.return_value = {"clans": []}
        client = wtvector.WTVectorClient()
        with patch.object(wtvector.requests, "get", return_value=response) as get:
            self.assertEqual(client.get_json("data", {"season": ""}), {"clans": []})
            self.assertEqual(client.get_json("data", {"season": ""}), {"clans": []})
        get.assert_called_once()

    def test_http_and_json_errors_are_wrapped(self):
        for status in (202, 500):
            response = MagicMock(status_code=status)
            with self.subTest(status=status), patch.object(
                    wtvector.requests, "get", return_value=response):
                with self.assertRaises(wtvector.WTVectorError):
                    wtvector.WTVectorClient().get_json("data")
        response = MagicMock(status_code=200)
        response.json.side_effect = ValueError("bad json")
        with patch.object(wtvector.requests, "get", return_value=response):
            with self.assertRaises(wtvector.WTVectorError):
                wtvector.WTVectorClient().get_json("data")

    def test_squadron_and_leaderboard_have_ranks(self):
        payload = {"clans": [
            {"id": "1", "clan": "OTHER", "rating": 100},
            {"id": "2", "clan": "[=REIZ=]", "rating": 200, "battles": 10},
        ]}
        client = wtvector.WTVectorClient()
        client.get_json = MagicMock(return_value=payload)
        clan = client.get_squadron("REIZ")
        self.assertEqual((clan["tag"], clan["rank"], clan["clans_count"]),
                         ("[=REIZ=]", 2, 2))
        leaders = client.get_clan_leaderboard(limit=1)
        self.assertEqual([(row["tag"], row["rank"]) for row in leaders], [("OTHER", 1)])


class WTVectorAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = load_app()

    def setUp(self):
        self.app.set_language("en")
        self.clan = {
            "id": "2", "tag": "REIZ", "battles": 100, "wins": 80,
            "win_rate": 80.0, "rating": 47894, "ceiling": 49896.0,
            "players": 12, "rank": 2, "clans_count": 674,
        }
        self.data = {
            "name": "Example", "tag": "REIZ", "members_count": 2,
            "fetched_at": "2026-11-01T10:00:00+00:00",
            "members": [member("Alice", 100), member("Bob", 0)],
        }

    def test_enrichment_is_optional_and_does_not_mutate_the_snapshot(self):
        client = MagicMock()
        client.get_squadron.return_value = self.clan
        client.get_clan_leaderboard.return_value = [self.clan]
        client.get_records.return_value = {"boards": {"rating": [
            {"id": "1", "name": "Alice", "battles": 10, "value": 100},
        ]}}
        original = dict(self.data)
        enriched = self.app.enrich_with_wtvector(
            self.data, {"wtvector_enabled": True}, client)
        self.assertEqual(enriched["wtvector"]["clan"], self.clan)
        self.assertEqual(enriched["wtvector"]["records"][0]["entries"][0]["name"],
                         "Alice")
        self.assertEqual(self.data, original)
        disabled = self.app.enrich_with_wtvector(
            self.data, {"wtvector_enabled": False}, client)
        self.assertNotIn("wtvector", disabled)

    def test_enrichment_failure_keeps_the_squadron_data(self):
        client = MagicMock()
        client.get_squadron.side_effect = wtvector.WTVectorError("down")
        client.get_clan_leaderboard.side_effect = wtvector.WTVectorError("down")
        client.get_records.side_effect = wtvector.WTVectorError("down")
        enriched = self.app.enrich_with_wtvector(
            self.data, {"wtvector_enabled": True}, client)
        self.assertEqual(enriched["members"], self.data["members"])
        self.assertIsNone(enriched["wtvector"]["clan"])
        self.assertIn("down", enriched["wtvector"]["error"])

    def test_discord_and_season_reports_include_aggregate_wtvector_data(self):
        enriched = dict(self.data)
        enriched["wtvector"] = {
            "clan": self.clan,
            "records": [{"key": "rating", "entries": [
                {"name": "Alice", "value": 100, "battles": 10},
            ]}],
        }
        payload = self.app.build_discord_payload(enriched)
        fields = {field["name"]: field["value"]
                  for field in payload["embeds"][0]["fields"]}
        self.assertEqual(fields["WTVector · Rating"], "47,894")
        self.assertEqual(fields["WTVector · Win rate"], "80.0 %")
        self.assertNotIn("Alice", str(payload))
        schedule = {
            "season_start": dt.date(2026, 11, 1),
            "season_end": dt.date(2026, 12, 31),
            "source": "wtvector", "current_week": 2,
            "sessions": [{"region": "EU", "startsAt": "2026-11-08T18:00:00+00:00",
                          "endsAt": "2026-11-08T20:00:00+00:00"}],
        }
        report = self.app.build_season_report(enriched, [], schedule)
        self.assertEqual(report["wtvector"]["clan"]["tag"], "REIZ")
        self.assertEqual(report["calendar"]["current_week"], 2)

    def test_timed_calendar_contains_weeks_and_sessions(self):
        schedule = wtvector.parse_schedule({
            "season": "2026-S6", "currentWeek": 0,
            "weeks": [{"week": 0, "br": 14.7,
                       "startsAt": "2026-11-01T18:00:00+00:00",
                       "endsAt": "2026-11-08T18:00:00+00:00"}],
            "sessions": [{"region": "EU",
                          "startsAt": "2026-11-01T18:00:00+00:00",
                          "endsAt": "2026-11-01T20:00:00+00:00"}],
        }, "2026-11-01T10:00:00+00:00")
        ics = self.app.season_ics(schedule)
        self.assertEqual(ics.count("BEGIN:VEVENT"), 2)
        self.assertIn("DTSTART:20261101T180000Z", ics)
        self.assertIn("DTEND:20261101T200000Z", ics)
        self.assertIn("TRIGGER;VALUE=DURATION:-PT1H", ics)
        self.assertNotIn("DTSTART;VALUE=DATE", ics)

    def test_wtvector_schedule_falls_back_to_existing_sources(self):
        today = dt.date(2026, 11, 1)
        with patch.object(self.app, "fetch_wtvector_schedule",
                          side_effect=wtvector.WTVectorError("down")), \
                patch.object(self.app, "fetch_forum_schedule",
                             return_value={"season_end": dt.date(2026, 12, 31)}), \
                patch.object(self.app, "fetch_file_schedule") as file_schedule:
            schedule = self.app.fetch_season_schedule(
                today, use_wtvector=True, client=MagicMock())
        self.assertEqual(schedule["source"], "forum")
        file_schedule.assert_not_called()


if __name__ == "__main__":
    unittest.main()
