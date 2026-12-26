"""Tests of the parsing and data logic in wt-platoon.py.

GTK is replaced by a stub: only the pure functions are exercised, the
interface itself is not."""
import datetime as dt
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent

try:
    import bs4
    import requests  # noqa: F401
except ImportError:  # CI installs them; local runs without them skip
    bs4 = None


def load_app():
    gi = types.ModuleType("gi")
    gi.require_version = lambda *a: None
    repo = MagicMock()
    for name in ("Dialog", "PreferencesWindow", "ApplicationWindow", "Application"):
        setattr(repo.Adw, name, type(name, (), {}))
    gi.repository = repo
    sys.modules.update({"gi": gi, "gi.repository": repo})
    spec = importlib.util.spec_from_file_location("wt_platoon_app", ROOT / "wt-platoon.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def member(name, activity, rank="Private", joined="01.02.2025", rating=0):
    return {"name": name, "activity": activity, "personal_rating": rating,
            "rank": rank, "joined": joined}


def stats(activity, rating=0):
    return {"activity": activity, "rating": rating}


@unittest.skipIf(bs4 is None, "requests / beautifulsoup4 not installed")
class LogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = load_app()

    def setUp(self):
        self.app.set_language("en")  # the tests compare English texts

    def parse(self, rows):
        soup = bs4.BeautifulSoup(rows, "html.parser")
        return soup

    def test_parsers_read_every_member_and_role_keys(self):
        cells = [["1", "Pixtolero", "0", "3960", "Commander", "02.10.2022"],
                 ["2", "LeCorsair", "0", "0", "clan/sergeant", "22.10.2022"],
                 ["3", "guga@psn", "0", "2334", "Private", "06.11.2022"]]
        table = "<table>" + "".join(
            "<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in cells
        ) + "</table>"
        flat = "".join(f"<div>{c}</div>" for r in cells for c in r)
        for html, parser in ((table, self.app._parse_table), (flat, self.app._parse_text)):
            got = parser(self.parse(html))
            self.assertEqual([m["name"] for m in got], ["Pixtolero", "LeCorsair", "guga@psn"])
            self.assertEqual(got[1]["rank"], "Sergeant")
            self.assertEqual((got[0]["personal_rating"], got[0]["activity"]), (0, 3960))

    def test_regular_members_and_unreadable_rows(self):
        rows = [["1", "Boss", "0", "10", "Commander", "02.10.2022"],
                ["2", "Reg", "0", "20", "clan/regular", "06.11.2022"],
                ["3", "Odd", "0", "30", "clan/unknown", "06.11.2022"],
                ["4", "Last", "0", "40", "clan/sergeant", "31.12.2022"]]
        table = "<table>" + "".join(
            "<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows
        ) + "</table>"
        flat = "".join(f"<div>{c}</div>" for r in rows for c in r)
        for html, parser in ((table, self.app._parse_table), (flat, self.app._parse_text)):
            got = parser(self.parse(html))
            self.assertEqual([(m["name"], m["rank"]) for m in got],
                             [("Boss", "Commander"), ("Reg", "Private"), ("Last", "Sergeant")])

    def test_description_between_count_and_creation_date(self):
        html = ("<div>Number of players: 3</div><p>We play SQB.<br>Mic required.</p>"
                "<div>Date of creation: 01.01.2020</div>")
        got = self.app._parse_description(self.parse(html))
        self.assertEqual(got, "We play SQB.\nMic required.")

    def test_sorting(self):
        people = [member("bob", 5, "Private", "01.02.2025"),
                  member("Alice", 5, "Commander", "30.01.2024"),
                  member("carl", None, "Sergeant", "02.01.2026")]
        names = lambda by, rev=False: [m["name"] for m in self.app.sort_members(people, by, rev)]
        self.assertEqual(names("name"), ["Alice", "bob", "carl"])
        self.assertEqual(names("name", True), ["carl", "bob", "Alice"])
        self.assertEqual(names("activity"), ["Alice", "bob", "carl"])
        self.assertEqual(names("rank"), ["Alice", "carl", "bob"])
        self.assertEqual(names("joined"), ["carl", "bob", "Alice"])

    def test_autostart_entry_is_written_and_removed(self):
        import tempfile
        from pathlib import Path
        cmd = ["/home/me/My Apps/wt-platoon", "--x"]
        text = self.app.autostart_entry(cmd)
        self.assertIn('Exec="/home/me/My Apps/wt-platoon" "--x" "--background"\n', text)
        self.assertIn("Icon=io.github.pixtolero.WTPlatoon", text)
        self.assertIn('"a\\"b\\$c"', self.app.autostart_entry(['a"b$c']))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "autostart" / "x.desktop"
            self.app.set_autostart(True, path, ["wt-platoon"])
            self.assertIn('Exec="wt-platoon" "--background"', path.read_text())
            self.app.set_autostart(False, path)
            self.assertFalse(path.exists())
            self.app.set_autostart(False, path)  # already gone: no error

    def test_launch_command_uses_the_installed_launcher_only_when_installed(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "share"
            script = data / "wt-platoon" / "wt-platoon.py"
            script.parent.mkdir(parents=True)
            script.write_text("")
            self.assertEqual(self.app.launch_command(script, data)[1:], [str(script)])
            other = Path(tmp) / "checkout.py"
            other.write_text("")
            self.assertEqual(self.app.launch_command(other, data)[1:], [str(other)])

    def test_background_fetch_is_due_by_age(self):
        import datetime as dt
        now = dt.datetime(2026, 12, 9, 12, 0, tzinfo=dt.timezone.utc)
        at = lambda hours: {"fetched_at": (now - dt.timedelta(hours=hours)).isoformat()}  # noqa: E731
        self.assertTrue(self.app.due_for_fetch(None, 6, now))
        self.assertTrue(self.app.due_for_fetch({"fetched_at": "garbage"}, 6, now))
        self.assertFalse(self.app.due_for_fetch(at(5.9), 6, now))
        self.assertTrue(self.app.due_for_fetch(at(6), 6, now))

    def test_sre_ranking(self):
        people = [member("bob", 0, rating=900), member("zed", 0, rating=1500),
                  member("Alice", 0, rating=900), member("idle", 50, rating=0),
                  member("unknown", 50, rating=None), member("carl", 0, rating=10)]
        got = [(pos, m["name"]) for pos, m in self.app.sre_ranking(people)]
        self.assertEqual(got, [(1, "zed"), (2, "Alice"), (2, "bob"), (4, "carl")])
        self.assertEqual(self.app.sre_ranking([member("idle", 50)]), [])
        self.assertEqual(self.app.sre_ranking([]), [])

    def test_history_round_trip_and_daily_replacement(self):
        db = Path(tempfile.mkdtemp()) / "h.db"
        data = {"tag": "T", "fetched_at": "2026-12-03T10:00:00+00:00",
                "members": [member("a", 0), member("b", 10)], "members_count": 2}
        self.assertTrue(self.app.save_snapshot(data, db))
        self.assertTrue(self.app.save_snapshot(data, db))  # same day: replaced
        self.assertFalse(self.app.save_snapshot({**data, "members_count": 3}, db))
        history = self.app.load_history("t", db)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0][1]["b"], {"rating": 0, "activity": 10})
        with sqlite3.connect(db) as conn:
            self.assertEqual(conn.execute("select count(*) from snapshots").fetchone()[0], 1)

    def test_roster_changes(self):
        d = [dt.date(2026, 12, i) for i in (1, 2)]
        history = [(d[0], {"a": stats(1)}), (d[1], {"a": stats(2), "b": stats(0)})]
        self.assertEqual(self.app.roster_changes(history), [(d[1], ["b"], [])])

    def test_inactive_since_counts_the_current_run_only(self):
        d = [dt.date(2026, 12, i) for i in range(1, 6)]
        history = [
            (d[0], {"a": stats(0), "b": stats(0), "c": stats(5)}),
            (d[1], {"a": stats(7), "b": stats(0), "c": stats(0)}),
            (d[2], {"a": stats(0), "b": stats(0), "c": stats(0)}),
            (d[3], {"a": stats(0), "b": stats(0), "c": stats(0)}),
            (d[4], {"a": stats(0), "b": stats(3), "c": stats(0), "n": stats(0)}),
        ]
        since = self.app.inactive_since(history)
        self.assertEqual(since, {"a": d[2], "c": d[1], "n": d[4]})
        self.assertEqual(self.app.inactive_since([]), {})

    def test_averages_ignore_zero(self):
        members = {"a": stats(0), "b": stats(10), "c": stats(20)}
        self.assertEqual(self.app.average_activity(members), 15)
        self.assertEqual(self.app.active_count(members), 2)
        self.assertIsNone(self.app.average_rating(members))

    def _discord_data(self):
        return {"name": "@everyone", "tag": "T", "members_count": 4,
                "fetched_at": "2026-12-03T10:00:00+00:00",
                "members": [member("Alice_*", 0), member("Bob", 50), member("Cy", 300),
                            member("New", 500)]}

    def test_discord_payload_uses_activity_and_hides_names(self):
        payload = self.app.build_discord_payload(self._discord_data())
        fields = {f["name"]: f["value"] for f in payload["embeds"][0]["fields"]}
        self.assertEqual(payload["allowed_mentions"], {"parse": []})
        self.assertEqual((fields["With activity"], fields["No activity"], fields["Avg activity"],
                          fields["Max activity"]), ("3", "1", "283", "500"))
        self.assertNotIn("Avg SRE rating", fields)
        self.assertNotIn("Arrivals", fields)  # no earlier record
        self.assertEqual(len(payload["embeds"]), 3)  # summary, critical, watch
        self.assertEqual([e["color"] for e in payload["embeds"][1:]], [0xED4245, 0xFAA61A])
        for name in ("Alice", "Bob", "Cy", "New"):
            self.assertNotIn(name, str(payload))

    def test_discord_names_are_opt_in_and_escaped(self):
        import datetime as dt
        history = [(dt.date(2026, 12, 2), {"Alice_*": stats(0), "Gone": stats(10)})]
        payload = self.app.build_discord_payload(self._discord_data(), history, names=True)
        text = str(payload)
        self.assertIn("Alice\\\\_\\\\*", text)  # Markdown escaped
        self.assertIn("➕ New", text)
        self.assertIn("➖ Gone", text)
        fields = {f["name"]: f["value"] for f in payload["embeds"][0]["fields"]}
        self.assertEqual((fields["Arrivals"], fields["Departures"]), ("3", "1"))

    def test_discord_no_alert_when_everyone_is_active(self):
        data = self._discord_data()
        data["members"] = [member("Cy", 300), member("New", 500)]
        payload = self.app.build_discord_payload(data)
        self.assertEqual(payload["embeds"][1]["title"], "✅ No alert")

    def test_discord_long_lists_are_truncated(self):
        data = self._discord_data()
        data["members"] = [member(f"P{i}", 0) for i in range(25)]
        payload = self.app.build_discord_payload(data, names=True)
        self.assertIn("+5 more", payload["embeds"][1]["description"])
        self.assertIn("`0 pts` **P0** · Private\n", payload["embeds"][1]["description"])
        self.assertEqual([("footer" in e) for e in payload["embeds"]], [False, True])

    def test_inactivity_report(self):
        import datetime as dt
        d = lambda n: dt.date(2026, 12, n)  # noqa: E731
        history = [
            (d(1), {"A": stats(50), "B": stats(0), "C": stats(0), "D": stats(0)}),
            (d(2), {"A": stats(0), "B": stats(0), "C": stats(7), "D": stats(0)}),
            (d(3), {"A": stats(0), "B": stats(0), "C": stats(0), "D": stats(0)}),
        ]
        members = [member("A", 0), member("B", 0), member("C", 0), member("D", 0),
                   member("E", 5), member("New", 0)]
        report = self.app.inactivity_report(members, history, 3)
        self.assertEqual([(r["name"], r["days"]) for r in report], [("B", 3), ("D", 3)])
        self.assertIsNone(report[0]["last_active"])  # never active since records began
        two = self.app.inactivity_report(members, history, 2)
        self.assertEqual([r["name"] for r in two], ["B", "D", "A"])
        a = next(r for r in two if r["name"] == "A")
        self.assertEqual((a["since"], a["last_active"], a["last_points"]),
                         (d(2), d(1), 50))
        self.assertEqual(self.app.inactivity_report(members, [], 1), [])

    def test_inactivity_counts_recorded_days_only(self):
        history = [(dt.date(2026, 12, 1), {"A": stats(0)}),
                   (dt.date(2026, 12, 10), {"A": stats(0)})]
        report = self.app.inactivity_report([member("A", 0)], history, 2)
        self.assertEqual(report[0]["days"], 2)
        self.assertEqual(self.app.inactivity_report([member("A", 0)], history, 3), [])

    def test_incomplete_list_reports_no_departure_and_waits(self):
        data = {**self._discord_data(), "members_count": 5}
        history = [(dt.date(2026, 12, 2), {"Gone": stats(10)})]
        payload = self.app.build_discord_payload(data, history, names=True)
        self.assertNotIn("Gone", str(payload))
        fields = [f["name"] for f in payload["embeds"][0]["fields"]]
        self.assertNotIn("Departures", fields)
        sent = []
        cfg = {"discord_webhook": "x", "discord_weekly": True}
        path = Path(tempfile.mkdtemp()) / "weekly.json"
        self.assertFalse(self.app.send_weekly_if_due(
            cfg, data, history, path, lambda *a, **k: sent.append(a)))
        self.assertEqual(sent, [])
        self.assertFalse(path.exists())

    def test_failed_fetches_are_spaced_out(self):
        now = dt.datetime(2026, 12, 9, 12, 0, tzinfo=dt.timezone.utc)
        ok = lambda n, minutes: self.app.retry_allowed(  # noqa: E731
            n, now - dt.timedelta(minutes=minutes), 6, now)
        self.assertTrue(self.app.retry_allowed(0, None, 6, now))
        self.assertTrue(ok(1, 10))
        self.assertFalse(ok(3, 30))
        self.assertTrue(ok(3, 40))
        self.assertFalse(ok(100, 300))  # capped at the fetch interval
        self.assertTrue(ok(100, 360))

    def test_schedule_is_read_from_the_opening_post(self):
        title = "Season Schedule (01.11 - 31.12.2026)"
        post = lambda text: (f"<item><title>{title}</title>"  # noqa: E731
                             f"<description>{text}</description></item>")
        feed = ("<rss><channel>" + post("Thanks!")
                + post("1 week max BR 14.7 (01.11 — 08.11)") + "</channel></rss>")
        response = MagicMock(content=feed.encode("utf-8"))
        with patch.object(self.app, "_resolve_season_feed_url", return_value="u"), \
                patch.object(self.app.requests, "get", return_value=response):
            schedule = self.app.fetch_forum_schedule()
        self.assertEqual([w["br"] for w in schedule["weeks"]], [14.7])

    def test_season_file(self):
        content = {"season_start": "2027-01-01", "season_end": "2027-02-28", "weeks": [
            {"start": "2027-02-22", "end": "2027-02-28", "br": 4.7, "end_of_season": True},
            {"start": "2027-01-01", "end": "2027-01-07", "br": 14.7}]}
        schedule = self.app.parse_season_file(content)
        self.assertEqual([w["num"] for w in schedule["weeks"]], [1, None])
        for bad in ({}, [], {**content, "season_end": "2026-01-01"},
                    {**content, "weeks": [{"br": 1}]}):
            with self.assertRaises(ValueError):
                self.app.parse_season_file(bad)
        shipped = json.loads((ROOT / "data" / "season.json").read_text(encoding="utf-8"))
        self.app.parse_season_file(shipped)

    def test_season_source_and_alert(self):
        today = dt.date(2027, 1, 10)
        old = {"season_end": dt.date(2026, 12, 31)}
        new = {"season_end": dt.date(2027, 2, 28)}

        def run(forum, saved):
            def fake(value):
                if value is None:
                    return MagicMock(side_effect=ValueError("down"))
                return MagicMock(return_value=value)
            with patch.object(self.app, "fetch_forum_schedule", fake(forum)), \
                    patch.object(self.app, "fetch_file_schedule", fake(saved)):
                s = self.app.fetch_season_schedule(today)
            return s["source"], self.app.season_alert(s, today) is not None

        self.assertEqual(run(new, old), ("forum", False))
        self.assertEqual(run(None, new), ("file", True))   # forum closed
        self.assertEqual(run(old, new), ("file", False))   # forum frozen
        self.assertEqual(run(old, None), ("forum", True))
        self.assertEqual(run(None, old), ("file", True))
        with self.assertRaises(ValueError):
            run(None, None)

    def test_flatpak_keeps_files_in_the_xdg_folders(self):
        with patch.dict(os.environ, {"XDG_DATA_HOME": "/sandbox/data"}):
            self.assertEqual(self.app.user_dir("XDG_DATA_HOME", ".local/share", True),
                             Path("/sandbox/data"))
            self.assertEqual(self.app.user_dir("XDG_DATA_HOME", ".local/share", False),
                             Path.home() / ".local/share")

    def test_launch_command_uses_the_package_wrapper(self):
        with patch.dict(os.environ, {"WT_PLATOON_LAUNCHER": "/nix/x/bin/wt-platoon"}), \
                patch.object(self.app.shutil, "which", return_value=None):
            self.assertEqual(self.app.launch_command(), ["/nix/x/bin/wt-platoon"])

    def test_daily_summary_is_opt_in_and_sent_once_a_day(self):
        cfg = {"discord_webhook": "x", "discord_daily": True}
        data = self._discord_data()
        path = Path(tempfile.mkdtemp()) / "daily.json"
        noon = lambda day: {**data, "fetched_at": f"2026-12-{day:02d}T12:00:00+00:00"}  # noqa: E731
        sent = []

        def send(day, **extra):
            return self.app.send_daily_if_due(
                {**cfg, **extra}, noon(day), [], path, lambda *a: sent.append(a))

        self.assertFalse(send(3, discord_daily=False))
        self.assertFalse(send(3, discord_webhook=""))
        self.assertTrue(send(3))
        self.assertFalse(send(3))
        self.assertTrue(send(4))
        self.assertFalse(self.app.send_daily_if_due(
            cfg, {**noon(5), "members_count": 99}, [], path, lambda *a: sent.append(a)))
        self.assertEqual(len(sent), 2)

    def test_newer_version(self):
        newer = self.app.newer_version
        self.assertEqual(newer("v1.10.0", "1.9.9"), "1.10.0")
        self.assertEqual(newer("v1.3.0", "1.3.0-rc.1"), "1.3.0")
        for tag, current in (("v1.2.2", "1.2.2"), ("v1.2.1", "1.2.2"),
                             ("nightly", "1.2.2"), ("", "1.2.2")):
            self.assertIsNone(newer(tag, current))

    def test_update_check_is_silent_when_it_fails(self):
        response = MagicMock()
        response.json.return_value = {"tag_name": "v999.0.0"}
        with patch.object(self.app.requests, "get", return_value=response):
            self.assertEqual(self.app.check_for_update(), "999.0.0")
        response.json.return_value = {"message": "rate limit"}
        with patch.object(self.app.requests, "get", return_value=response):
            self.assertIsNone(self.app.check_for_update())
        offline = self.app.requests.ConnectionError()
        with patch.object(self.app.requests, "get", side_effect=offline):
            self.assertIsNone(self.app.check_for_update())

    def test_missing_autostart_entry_is_restored(self):
        path = Path(tempfile.mkdtemp()) / "autostart" / "app.desktop"
        on = {"autostart": True, "background": True}
        for cfg in ({"autostart": False, "background": True},
                    {"autostart": True, "background": False}):
            self.app.repair_autostart(cfg, path, ["/usr/bin/wt-platoon"])
            self.assertFalse(path.exists())
        self.app.repair_autostart(on, path, ["/usr/bin/wt-platoon"])
        self.assertIn('Exec="/usr/bin/wt-platoon" "--background"',
                      path.read_text(encoding="utf-8"))
        path.write_text("edited", encoding="utf-8")
        self.app.repair_autostart(on, path, ["/usr/bin/wt-platoon"])
        self.assertEqual(path.read_text(encoding="utf-8"), "edited")

    def test_csv_helpers(self):
        self.assertEqual(self.app.csv_safe("=1+1"), "'=1+1")
        self.assertEqual(self.app.csv_safe("Bob"), "Bob")
        self.assertEqual(self.app.csv_safe(5), 5)
        self.assertEqual(self.app.iso_date("03.12.2026"), "2026-12-03")
        self.assertEqual(self.app.iso_date("n/a"), "n/a")

    def test_evolution_and_its_line(self):
        import datetime as dt
        d = lambda n: dt.date(2026, 12, n)  # noqa: E731
        history = [(d(1), {"A": stats(100), "Gone": stats(100)}),
                   (d(4), {"A": stats(100), "B": stats(300)})]
        members = [member("A", 200), member("B", 400), member("N1", 0), member("N2", 0)]
        ev = self.app.evolution(members, history, d(7))
        self.assertEqual((ev["since"], ev["joined"], ev["left"]), (d(4), ["N1", "N2"], []))
        self.assertEqual(ev["avg_change"], 300 - 200)
        self.assertEqual(self.app.format_evolution(ev),
                         "Since 04 Dec: arrivals 2, departures 0, average activity +100")
        week = self.app.evolution(members, history, d(9), days=7)  # d(1) is old enough
        self.assertEqual((week["since"], week["left"]), (d(1), ["Gone"]))
        young = self.app.evolution(members, history, d(5), days=7)  # falls back to oldest
        self.assertEqual(young["since"], d(1))
        self.assertIsNone(self.app.evolution(members, history, d(1)))
        self.assertIsNone(self.app.evolution(members, [], d(7)))

    def test_weekly_summary_is_opt_in_and_sent_once_a_week(self):
        import datetime as dt
        import tempfile
        from pathlib import Path
        data = self._discord_data()  # fetched 2026-12-03
        cfg = {"discord_webhook": "https://discord.com/api/webhooks/1/a",
               "discord_weekly": True, "discord_names": False}
        sent = []
        sender = lambda *a, **k: sent.append((a, k))  # noqa: E731
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "weekly.json"
            send = self.app.send_weekly_if_due
            self.assertFalse(send({**cfg, "discord_weekly": False}, data, [], path, sender))
            self.assertFalse(send({**cfg, "discord_webhook": ""}, data, [], path, sender))
            self.assertEqual(sent, [])
            self.assertTrue(send(cfg, data, [], path, sender))
            self.assertTrue(sent[0][1]["weekly"])
            self.assertFalse(send(cfg, data, [], path, sender))  # same week
            later = {**data, "fetched_at": "2026-12-09T10:00:00+00:00"}
            self.assertFalse(send(cfg, later, [], path, sender))  # 6 days
            later = {**data, "fetched_at": "2026-12-10T10:00:00+00:00"}
            self.assertTrue(send(cfg, later, [], path, sender))  # 7 days
            self.assertEqual(len(sent), 2)
            path.write_text("garbage")
            self.assertTrue(self.app.weekly_due(dt.date(2026, 12, 10), path))

    def test_weekly_payload_mentions_the_period(self):
        import datetime as dt
        history = [(dt.date(2026, 11, 26), {"Gone": stats(5)})]
        payload = self.app.build_discord_payload(self._discord_data(), history, weekly=True)
        self.assertEqual(payload["embeds"][0]["description"], "Weekly summary since 26 Nov")

    def test_user_agent_is_honest(self):
        ua = self.app.UA["User-Agent"]
        self.assertTrue(ua.startswith("wt-platoon/"))
        self.assertIn("github.com/pixtolero/wt-platoon", ua)
        self.assertNotIn("Mozilla", ua)

    def test_recent_data_is_reused_instead_of_a_new_request(self):
        import datetime as dt
        import tempfile
        from pathlib import Path
        now = dt.datetime(2026, 12, 7, 10, 0, tzinfo=dt.timezone.utc)
        data = {"tag": "PIXTO", "members": [],
                "fetched_at": (now - dt.timedelta(seconds=120)).isoformat()}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "squadron.json"
            self.assertIsNone(self.app.cached_squadron("PIXTO", path, now))  # no file
            self.app.store_squadron(data, path)
            self.assertEqual(self.app.cached_squadron("pixto", path, now), data)
            self.assertIsNone(self.app.cached_squadron("OTHER", path, now))
            later = now + dt.timedelta(seconds=self.app.REFRESH_COOLDOWN)
            self.assertIsNone(self.app.cached_squadron("PIXTO", path, later))
            path.write_text("not json")
            self.assertIsNone(self.app.cached_squadron("PIXTO", path, now))

    def test_squadron_tag_config_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps({"squadron_tag": "PIXTO"}), encoding="utf-8")
            with patch.object(self.app, "CONFIG_FILE", path):
                cfg = self.app.load_config()
        self.assertEqual(cfg["squadron_tags"], ["PIXTO"])
        self.app.set_squadron_tags(cfg, ["PIXTO", "other", "Other"], "OTHER")
        self.assertEqual(cfg["squadron_tags"], ["PIXTO", "other"])
        self.assertEqual(cfg["squadron_tag"], "other")
        self.app.set_squadron_tags(cfg, [], "")
        self.assertEqual((cfg["squadron_tags"], cfg["squadron_tag"]), ([], ""))

    def test_cache_keeps_multiple_squadrons(self):
        now = dt.datetime(2026, 12, 7, 10, 0, tzinfo=dt.timezone.utc)
        first = {"tag": "PIXTO", "fetched_at": now.isoformat()}
        second = {**first, "tag": "OTHER"}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "squadron.json"
            self.app.store_squadron(first, path)
            self.app.store_squadron(second, path)
            self.assertEqual(self.app.cached_squadron("PIXTO", path, now), first)
            self.assertEqual(self.app.cached_squadron("other", path, now), second)
            legacy = Path(tmp) / "legacy.json"
            legacy.write_text(json.dumps(first), encoding="utf-8")
            self.assertEqual(self.app.cached_squadron("PIXTO", legacy, now), first)

    def test_daily_summary_state_is_per_squadron(self):
        data = self._discord_data()
        other = {**data, "tag": "OTHER"}
        cfg = {"discord_webhook": "https://discord.com/api/webhooks/1/a",
               "discord_daily": True}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "daily.json"
            sent = []

            def sender(_webhook, payload, *_args, **_kwargs):
                sent.append(payload["tag"])

            self.assertTrue(self.app.send_daily_if_due(cfg, data, [], path, sender))
            self.assertTrue(self.app.send_daily_if_due(cfg, other, [], path, sender))
            self.assertFalse(self.app.send_daily_if_due(cfg, data, [], path, sender))
            self.assertEqual(sent, ["T", "OTHER"])

    def test_weekly_summary_state_is_per_squadron(self):
        data = self._discord_data()
        other = {**data, "tag": "OTHER"}
        cfg = {"discord_webhook": "https://discord.com/api/webhooks/1/a",
               "discord_weekly": True}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "weekly.json"
            sent = []

            def sender(_webhook, payload, *_args, **_kwargs):
                sent.append(payload["tag"])

            self.assertTrue(self.app.send_weekly_if_due(cfg, data, [], path, sender))
            self.assertTrue(self.app.send_weekly_if_due(cfg, other, [], path, sender))
            self.assertFalse(self.app.send_weekly_if_due(cfg, data, [], path, sender))
            self.assertEqual(sent, ["T", "OTHER"])

    def test_snapshot_processes_every_squadron(self):
        cfg = {"squadron_tag": "T", "squadron_tags": ["T", "OTHER"],
               "language": "en", "discord_daily": False, "discord_weekly": False}
        data = self._discord_data()
        with patch.object(self.app, "load_config", return_value=cfg), \
                patch.object(self.app, "cached_squadron",
                             side_effect=lambda tag: {**data, "tag": tag}) as cached, \
                patch.object(self.app, "save_snapshot", return_value=True) as save, \
                patch.object(self.app, "load_history", return_value=[]), \
                patch.object(self.app, "send_daily_if_due", return_value=False), \
                patch.object(self.app, "send_weekly_if_due", return_value=False):
            result = self.app.run_snapshot()
        self.assertEqual(result, 0)
        self.assertEqual(cached.call_count, 2)
        self.assertEqual(save.call_count, 2)

    def test_keyboard_shortcuts(self):
        gdk = types.SimpleNamespace(
            ModifierType=types.SimpleNamespace(CONTROL_MASK=1), KEY_r=114, KEY_e=101
        )
        with patch.object(self.app, "Gdk", gdk):
            self.assertEqual(self.app.keyboard_action(114, 1), "refresh")
            self.assertEqual(self.app.keyboard_action(101, 1), "export")
            self.assertIsNone(self.app.keyboard_action(114, 0))
            self.assertIsNone(self.app.keyboard_action(999, 1))

    def test_member_notes_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "notes.db"
            self.assertEqual(self.app.load_notes("T", path), {})
            self.app.save_note("T", "Alice", "candidate", "Call Friday", path)
            self.app.save_note("T", "Bob", "invited", "", path)
            self.app.save_note("OTHER", "Alice", "other", "Other squadron", path)
            notes = self.app.load_notes("t", path)
            self.assertEqual(set(notes), {"Alice", "Bob"})
            self.assertEqual(notes["Alice"]["status"], "candidate")
            self.assertEqual(notes["Alice"]["note"], "Call Friday")
            self.app.save_note("T", "Alice", "confirmed", "Updated", path)
            self.assertEqual(self.app.load_notes("T", path)["Alice"]["status"], "confirmed")
            self.assertEqual(self.app.load_notes("OTHER", path)["Alice"]["note"],
                             "Other squadron")
        data = {"name": "Example", "tag": "T", "members_count": 1,
                "fetched_at": "2026-12-03T10:00:00+00:00",
                "members": [member("Alice", 10)]}
        payload = self.app.build_discord_payload(data, names=True)
        self.assertNotIn("Call Friday", str(payload))
        self.assertNotIn("Updated", str(payload))

    def test_season_calendar_ics(self):
        schedule = {
            "title": "Season, Schedule; Test",
            "fetched_at": "2026-10-01T10:00:00+00:00",
            "season_start": dt.date(2026, 11, 1),
            "season_end": dt.date(2026, 12, 31),
            "weeks": [
                {"num": 1, "br": 14.7, "start": dt.date(2026, 11, 1),
                 "end": dt.date(2026, 11, 8), "tail": False},
                {"num": None, "br": 4.7, "start": dt.date(2026, 12, 28),
                 "end": dt.date(2026, 12, 31), "tail": True},
            ],
        }
        ics = self.app.season_ics(schedule)
        self.assertEqual(ics.count("BEGIN:VEVENT"), 2)
        self.assertIn("DTSTART;VALUE=DATE:20261101", ics)
        self.assertIn("DTEND;VALUE=DATE:20261109", ics)
        self.assertIn("TRIGGER;VALUE=DURATION:-P1D", ics)
        self.assertIn("X-WR-CALNAME:Season\\, Schedule\\; Test", ics)
        self.assertNotIn("\n", ics.replace("\r\n", ""))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "season.ics"
            self.assertEqual(self.app.export_season_calendar(out, schedule), out)
            self.assertEqual(out.read_bytes(), ics.encode("utf-8"))

    def test_season_report(self):
        schedule = {"season_start": dt.date(2026, 11, 1),
                    "season_end": dt.date(2026, 12, 31)}
        data = {"tag": "T", "name": "Example", "members": [
            member("Alice", 100, rating=900), member("Bob", 0),
            member("Carol", 50, rating=500),
        ]}
        history = [
            (dt.date(2026, 11, 1), {"Alice": stats(0), "Bob": stats(0), "Old": stats(10)}),
            (dt.date(2026, 11, 2), {"Alice": stats(100), "Bob": stats(0), "Carol": stats(50)}),
            (dt.date(2026, 11, 3), {"Alice": stats(100), "Carol": stats(50)}),
        ]
        report = self.app.build_season_report(data, history, schedule)
        self.assertEqual(report["participants"], 2)
        self.assertEqual(report["participation_rate"], 66.7)
        self.assertEqual(report["regular_members"], 2)
        self.assertEqual(report["arrivals"], ["Carol"])
        self.assertEqual(report["departures"], ["Old"])
        self.assertEqual([row["name"] for row in report["ranking"]], ["Alice", "Carol"])
        self.assertEqual(report["members"][0]["active_days"], 2)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "season.json"
            self.assertEqual(self.app.export_season_report(out, data, history, schedule), out)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8")), report)

    def test_history_backup_round_trip(self):
        first = {"tag": "PIXTO", "fetched_at": "2026-12-03T10:00:00+00:00",
                 "members_count": 2, "members": [member("Alice", 100), member("Bob", 0)]}
        second = {"tag": "OTHER", "fetched_at": "2026-12-04T10:00:00+00:00",
                  "members_count": 1, "members": [member("Carol", 50)]}
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "history.db"
            backup = Path(tmp) / "backup.json"
            restored = Path(tmp) / "restored.db"
            self.assertTrue(self.app.save_snapshot(first, db))
            self.assertTrue(self.app.save_snapshot(second, db))
            self.assertEqual(self.app.export_history(backup, db), backup)
            with self.assertRaises(ValueError):
                self.app.export_history(db, db)
            payload = json.loads(backup.read_text(encoding="utf-8"))
            self.assertEqual(set(payload), {"format", "version", "snapshots"})
            self.assertEqual(len(payload["snapshots"]), 2)
            self.assertEqual(self.app.import_history(backup, restored), 2)
            self.assertEqual(self.app.load_history("PIXTO".lower(), restored),
                             self.app.load_history("PIXTO", db))
            self.assertEqual(self.app.load_history("other", restored),
                             self.app.load_history("OTHER", db))

    def test_history_backup_rejects_invalid_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "invalid.json"
            db = Path(tmp) / "history.db"
            source.write_text(json.dumps({"format": "wrong"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                self.app.import_history(source, db)
            self.assertFalse(db.exists())
            with self.assertRaises(ValueError):
                self.app.export_history(Path(tmp) / "empty.json", db)

    def test_discord_url_must_be_a_webhook(self):
        with self.assertRaises(ValueError):
            self.app.send_discord("https://example.com/api/webhooks/1/a", {})

    def test_activity_histogram_has_its_own_zero_bar(self):
        texts = []
        cr = MagicMock()
        cr.text_extents.return_value = (0, 0, 20, 8)
        cr.show_text.side_effect = texts.append
        fake = types.SimpleNamespace(data={"members": [
            {"activity": a} for a in (0, 0, 1, 396, 397, 3960, 3600)] + [{"activity": None}]})
        self.app.MainWindow._draw_histogram_inner(fake, cr, 800, 260)
        self.assertEqual(texts[:4], ["2", "0", "2", "396"])  # zero bar, then 1-396
        self.assertIn("3,960", texts)


if __name__ == "__main__":
    unittest.main()
