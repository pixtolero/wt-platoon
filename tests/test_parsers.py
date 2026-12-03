"""Parser tests on hand-written samples (not captures of the real sites)."""

import datetime as dt

import pytest

from wtplatoon import avatars, config
from wtplatoon.export import write_csv
from wtplatoon.season import parse_season_feed
from wtplatoon.statshark import normalize_statshark_url, parse_statshark
from wtplatoon.warthunder import parse_squadron

ROW = ["1", "Alice", "1200", "1500", "Officer", "01.02.2026"]


def test_squadron_table():
    html = "<table><tr>" + "".join(f"<td>{c}</td>" for c in ROW) + "</tr></table>"
    member = parse_squadron(html, "TAG")["members"][0]
    assert (member["name"], member["sqb_rating"], member["personal_rating"]) == (
        "Alice", 1200, 1500)


def test_squadron_text_fallback():
    html = "".join(f"<div>{c}</div>" for c in ROW)
    assert parse_squadron(html, "TAG")["members"][0]["name"] == "Alice"


def test_squadron_empty():
    with pytest.raises(ValueError):
        parse_squadron("<html></html>", "TAG")


def test_season_across_new_year():
    xml = ("<rss><channel><item><title>Season (01.12 - 31.01.2027)</title>"
           "<description>1 week мах BR 14.7 (01.12 — 07.12) Until the end of season, "
           "max BR 4.7 (28.01 — 31.01)</description></item></channel></rss>")
    season = parse_season_feed(xml.encode(), "u")
    assert season["season_start"] == dt.date(2026, 12, 1)
    assert [w["br"] for w in season["weeks"]] == [14.7, 4.7]
    assert season["weeks"][1]["end"] == dt.date(2027, 1, 31)


def test_statshark():
    html = ('<meta name="description" content="War Thunder squadron X: 128 members, '
            '34 battles, 62% win rate.">')
    assert parse_statshark(html, "u")["members"] == 128
    assert normalize_statshark_url("statshark.net/squadron/12") == (
        "https://statshark.net/squadron/12")


def test_avatar_hints_match_whole_words():
    html = ('<img src="/java/x.png"><img src="/available.png">'
            '<img src="/img/ava/1.png">')
    assert avatars.find_avatar_urls(html, "https://warthunder.com/en/") == [
        "https://warthunder.com/img/ava/1.png"]


def test_missing_avatar_is_requested_once(tmp_path, monkeypatch):
    calls = []

    class Response:
        text = "<html></html>"

        def raise_for_status(self):
            pass

    monkeypatch.setattr(avatars, "AVATAR_DIR", tmp_path)
    monkeypatch.setattr(avatars.requests, "get",
                        lambda url, **kw: calls.append(url) or Response())
    assert avatars.fetch_avatar("bob") is None
    assert avatars.fetch_avatar("bob") is None
    assert len(calls) == 1


def test_save_config_reports_failure(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("")
    monkeypatch.setattr(config, "CONFIG_DIR", blocker / "dir")
    monkeypatch.setattr(config, "CONFIG_FILE", blocker / "dir" / "c.json")
    assert config.save_config({}) is False


def test_csv_neutralises_formulas(tmp_path):
    member = {"name": "=1+1", "rank": "Private", "personal_rating": 1,
              "sqb_rating": None, "joined": "01.02.2026"}
    write_csv(tmp_path / "m.csv", [member])
    assert "'=1+1" in (tmp_path / "m.csv").read_text()


@pytest.mark.parametrize("count", [
    "<div>Number of players: 1</div>",
    "<div><span>Number of players:</span> <b>1</b></div>",
])
def test_squadron_description(count):
    table = "<table><tr>" + "".join(f"<td>{c}</td>" for c in ROW) + "</tr></table>"
    html = (count + "<p>We play SQB.<br>Mic required.</p>"
            "<div>Date of creation: 01.01.2020</div>" + table)
    assert parse_squadron(html, "TAG")["description"] == "We play SQB.\nMic required."
    # without an end marker, nothing is guessed
    assert parse_squadron(count + "<p>x</p>" + table, "TAG")["description"] == ""
