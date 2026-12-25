"""Offline tests for the wtapi client and WTApi helpers in wt-platoon.

No network access: every request is mocked. GTK is stubbed like in
test_logic.py so wt-platoon.py can be imported without a display.
"""

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import wtapi
from wtapi import WTApiClient, WTApiError


def _response(status=200, payload=None, content=b""):
    resp = mock.Mock()
    resp.status_code = status
    resp.json.return_value = payload if payload is not None else {}
    resp.content = content
    resp.text = "error" if status != 200 else ""
    resp.raise_for_status.return_value = None
    return resp


def load_app():
    """Import wt-platoon.py with GTK stubbed (same approach as test_logic)."""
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


class WTApiClientTest(unittest.TestCase):
    def setUp(self):
        self.client = WTApiClient(api_key="test-key")

    def test_headers_include_bearer(self):
        headers = self.client._headers()
        self.assertEqual(headers["Authorization"], "Bearer test-key")

    def test_get_clan_requires_identifier(self):
        with self.assertRaises(ValueError):
            self.client.get_clan()

    def test_get_clan_sends_tag_header(self):
        with mock.patch("requests.post") as post:
            post.return_value = _response(200, {"name": "Test"})
            self.client.get_clan(tag="[TEST]")
        _, kwargs = post.call_args
        self.assertEqual(kwargs["headers"]["tag"], "[TEST]")
        self.assertIn("/v1/game/clan", post.call_args[0][0])

    def test_get_clan_prefers_id_over_tag(self):
        with mock.patch("requests.post") as post:
            post.return_value = _response(200, {})
            self.client.get_clan(tag="[TEST]", clan_id="42")
        _, kwargs = post.call_args
        self.assertEqual(kwargs["headers"]["id"], "42")
        self.assertNotIn("tag", kwargs["headers"])

    def test_get_online_validates_batch_size(self):
        with self.assertRaises(ValueError):
            self.client.get_online([str(i) for i in range(11)])

    def test_get_online_posts_uid_list(self):
        with mock.patch("requests.post") as post:
            post.return_value = _response(200, {"123": True})
            result = self.client.get_online(["123"])
        self.assertEqual(result, {"123": True})
        _, kwargs = post.call_args
        self.assertEqual(kwargs["json"], ["123"])

    def test_error_response_raises(self):
        with mock.patch("requests.post") as post:
            post.return_value = _response(404, {"error": "Clan is not exist"})
            with self.assertRaises(WTApiError) as ctx:
                self.client.get_clan(tag="[NOPE]")
        self.assertEqual(ctx.exception.status, 404)

    def test_render_heatmap_uses_render_host(self):
        with mock.patch("requests.post") as post:
            post.return_value = _response(200, content=b"webp-bytes")
            data = self.client.render_heatmap({"decimal_id": 1})
        self.assertEqual(data, b"webp-bytes")
        self.assertIn("render.wtapi.dev", post.call_args[0][0])

    def test_replay_ws_url(self):
        self.assertEqual(
            self.client.replay_ws_url("sqb"),
            "wss://wtapi.dev/v1/replays/ws/sqb",
        )
        with self.assertRaises(ValueError):
            self.client.replay_ws_url("custom")


class WTApiHelpersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = load_app()

    def test_fetch_online_status_disabled_without_key(self):
        cfg = {"wtapi_enabled": False, "wtapi_key": ""}
        result = self.app.fetch_online_status([{"name": "A", "uid": "1"}], cfg)
        self.assertEqual(result, {})

    def test_fetch_online_status_aggregates_batches(self):
        cfg = {"wtapi_enabled": True, "wtapi_key": "k"}
        members = [{"name": f"P{i}", "uid": str(i)} for i in range(12)]
        calls = []

        class FakeClient:
            def __init__(self, api_key):
                pass

            def get_online(self, batch):
                calls.append(list(batch))
                return {u: True for u in batch}

        with mock.patch.object(self.app, "WTApiClient", FakeClient):
            result = self.app.fetch_online_status(members, cfg)
        self.assertEqual(len(calls), 2)  # 10 + 2
        self.assertEqual(len(result), 12)
        self.assertTrue(all(result.values()))

    def test_fetch_online_status_skips_members_without_uid(self):
        cfg = {"wtapi_enabled": True, "wtapi_key": "k"}
        members = [{"name": "A", "uid": "1"}, {"name": "B"}]

        class FakeClient:
            def __init__(self, api_key):
                pass

            def get_online(self, batch):
                return {u: False for u in batch}

        with mock.patch.object(self.app, "WTApiClient", FakeClient):
            result = self.app.fetch_online_status(members, cfg)
        self.assertEqual(result, {"A": False})

    def test_fetch_heatmap_returns_none_when_disabled(self):
        cfg = {"wtapi_enabled": False}
        self.assertIsNone(self.app.fetch_heatmap(1, cfg))

    def test_fetch_heatmap_builds_config(self):
        cfg = {"wtapi_enabled": True, "wtapi_key": "k"}
        captured = {}

        class FakeClient:
            def __init__(self, api_key):
                pass

            def render_heatmap(self, config):
                captured.update(config)
                return b"webp"

        with mock.patch.object(self.app, "WTApiClient", FakeClient):
            data = self.app.fetch_heatmap(42, cfg, player_uid="7")
        self.assertEqual(data, b"webp")
        self.assertEqual(captured["decimal_id"], 42)
        self.assertIn("7", captured["player_configs"])

    def test_search_replays_returns_none_when_disabled(self):
        cfg = {"wtapi_enabled": False}
        self.assertIsNone(self.app.search_replays(clan_tag="[T]", cfg=cfg))

    def test_search_replays_passes_filters(self):
        cfg = {"wtapi_enabled": True, "wtapi_key": "k"}
        captured = {}

        class FakeResp:
            status_code = 200
            content = b"msgpack"

        class FakeClient:
            def __init__(self, api_key):
                pass

            def search_replays(self, filters):
                captured.update(filters)
                return FakeResp()

        with mock.patch.object(self.app, "WTApiClient", FakeClient):
            data = self.app.search_replays(clan_tag="[T]", player_name="Bob",
                                           count=3, cfg=cfg)
        self.assertEqual(data, b"msgpack")
        self.assertEqual(captured["clanTag"], "[T]")
        self.assertEqual(captured["playerName"], "Bob")
        self.assertEqual(captured["count"], 3)


class FetchSquadronDispatchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = load_app()

    def test_disabled_uses_web_parser(self):
        cfg = {"wtapi_enabled": False}
        with mock.patch.object(self.app, "_fetch_squadron_web") as web, \
                mock.patch.object(self.app, "_fetch_squadron_wtapi") as api:
            self.app.fetch_squadron("[T]", cfg)
        web.assert_called_once()
        api.assert_not_called()

    def test_enabled_uses_wtapi(self):
        cfg = {"wtapi_enabled": True, "wtapi_key": "k"}
        with mock.patch.object(self.app, "_fetch_squadron_web") as web, \
                mock.patch.object(self.app, "_fetch_squadron_wtapi") as api:
            self.app.fetch_squadron("[T]", cfg)
        api.assert_called_once_with("[T]", "k")
        web.assert_not_called()

    def test_wtapi_failure_falls_back_to_web(self):
        cfg = {"wtapi_enabled": True, "wtapi_key": "k"}
        with mock.patch.object(self.app, "_fetch_squadron_web") as web, \
                mock.patch.object(self.app, "_fetch_squadron_wtapi") as api:
            api.side_effect = WTApiError("boom", 502)
            self.app.fetch_squadron("[T]", cfg)
        web.assert_called_once()

    def test_wtapi_normalizes_members(self):
        cfg = {"wtapi_enabled": True, "wtapi_key": "k"}
        payload = {
            "name": "Test Squdv",
            "members": [
                {"name": "Alice", "rank": "Officer", "personalRating": 1500,
                 "activity": 42, "joined": "2025-01-01", "uid": 123},
            ],
        }

        class FakeClient:
            def __init__(self, api_key):
                pass

            def get_clan(self, tag=None, **kw):
                return payload

        with mock.patch.object(self.app, "WTApiClient", FakeClient):
            data = self.app._fetch_squadron_wtapi("[T]", "k")
        self.assertEqual(data["source"], "wtapi")
        self.assertEqual(data["name"], "Test Squdv")
        self.assertEqual(len(data["members"]), 1)
        self.assertEqual(data["members"][0]["name"], "Alice")
        self.assertEqual(data["members"][0]["uid"], "123")
        self.assertEqual(data["members"][0]["personal_rating"], 1500)


if __name__ == "__main__":
    unittest.main()
